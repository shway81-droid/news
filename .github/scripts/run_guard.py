"""중복 전송 방지 가드.

같은 워크플로우가 이번 전송 시각(슬롯) 이후 이미 성공했다면 이번 실행을 건너뛴다.

배경: GitHub의 schedule 이벤트는 몇 시간씩 늦게 도착할 수 있어서, 외부 스케줄러
(cron-job.org 등)가 정시에 workflow_dispatch로 실행하고 기존 schedule은 예비용으로 둔다.
이 가드가 없으면 늦게 도착한 schedule 실행이 같은 뉴스를 한 번 더 보낸다.

환경변수
  SLOT_KST           이 봇의 전송 시각 (KST, "HH:MM")
  FORCE              "true"면 가드를 무시하고 무조건 실행 (수동 재전송용)
  GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_RUN_ID, GITHUB_OUTPUT  (Actions가 제공)

결과: GITHUB_OUTPUT에 skip=true/false 기록.
API 오류 등으로 확인이 불가능하면 skip=false (안 보내는 것보다 중복이 낫다).
"""

import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
# 외부 스케줄러가 정각보다 살짝 일찍 호출돼도 같은 슬롯으로 인정하는 여유
SLOT_MARGIN = timedelta(minutes=5)


def slot_start(now_utc: datetime, slot_kst: str) -> datetime:
    """now 시점 기준, 가장 최근(이미 지난) 전송 슬롯 시각을 UTC로 반환."""
    hour, minute = map(int, slot_kst.split(":"))
    now_kst = now_utc.astimezone(KST)
    slot = now_kst.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot - SLOT_MARGIN > now_kst:
        slot -= timedelta(days=1)
    return (slot - SLOT_MARGIN).astimezone(timezone.utc)


def already_sent(runs: list, current_run_id: int) -> dict | None:
    """현재 실행을 제외하고 성공한 실행이 있으면 그 실행을 반환."""
    for run in runs:
        if run.get("id") != current_run_id and run.get("conclusion") == "success":
            return run
    return None


def api(method: str, path: str) -> dict:
    req = urllib.request.Request(
        f"https://api.github.com/{path}",
        method=method,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read()
        return json.loads(body) if body else {}


def decide() -> bool:
    """True면 건너뛴다."""
    if os.environ.get("FORCE", "").lower() == "true":
        print("FORCE=true → 가드 무시하고 실행합니다.")
        return False

    repo = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    since = slot_start(datetime.now(timezone.utc), os.environ["SLOT_KST"])

    workflow_id = api("GET", f"repos/{repo}/actions/runs/{run_id}")["workflow_id"]
    since_iso = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    runs = api(
        "GET",
        f"repos/{repo}/actions/workflows/{workflow_id}/runs"
        f"?created=%3E%3D{since_iso}&per_page=100",
    ).get("workflow_runs", [])

    print(f"이번 슬롯 시작(UTC): {since_iso}, 슬롯 이후 실행 {len(runs)}건")
    prev = already_sent(runs, run_id)
    if prev:
        print(
            f"이미 전송됨 → 건너뜁니다. (run {prev['id']}, "
            f"{prev['event']}, {prev['created_at']})"
        )
        return True
    print("이번 슬롯에 성공한 실행이 없음 → 전송합니다.")
    return False


def main() -> None:
    try:
        skip = decide()
    except Exception as e:  # 확인 실패 시에는 보내는 쪽으로
        print(f"가드 확인 실패({e}) → 전송합니다.", file=sys.stderr)
        skip = False

    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"skip={'true' if skip else 'false'}\n")

    if skip:
        # 건너뛴 실행은 '취소됨'으로 남겨, 다음 슬롯의 가드가 '성공'으로 오인하지 않게 한다.
        repo = os.environ["GITHUB_REPOSITORY"]
        run_id = os.environ["GITHUB_RUN_ID"]
        try:
            api("POST", f"repos/{repo}/actions/runs/{run_id}/cancel")
        except Exception as e:
            print(f"자기 취소 실패({e}) — 이후 단계는 skip 출력으로 건너뜁니다.", file=sys.stderr)


if __name__ == "__main__":
    main()
