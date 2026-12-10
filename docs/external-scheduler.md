# 외부 스케줄러 설정 안내 (cron-job.org)

> 현재(2026-12)는 **Claude 예약 작업**이 `repository_dispatch`로 정시 실행을 맡고 있습니다(CLAUDE.md 참고).
> 이 문서는 Claude 예약 작업 대신, 또는 함께 cron-job.org를 쓰고 싶을 때의 안내입니다.

## 왜 필요한가요?

GitHub Actions의 예약 실행(`schedule`)은 정해진 시각을 보장하지 않습니다.
이 저장소에서는 지연이 점점 길어져 2026년 12월에는 **5~24시간** 늦게 실행됐습니다.

| 기간 | 아침 브리핑(06:30) 평균 지연 |
|---|---|
| 2026년 6~7월 | 약 1시간 |
| 2026년 9월 | 약 2시간 |
| 2026년 10월 | 약 3시간 |
| 2026년 11월 | 약 5시간 |
| 2026년 12월 | 5~24시간 |

그래서 **외부 무료 스케줄러(cron-job.org)가 정시에 GitHub에 "지금 실행"을 요청**하게 합니다.
이렇게 요청한 실행은 보통 1분 안에 시작됩니다.

- GitHub 예약 실행은 **예비용**으로 그대로 둡니다. 외부 스케줄러가 실패한 날에만 늦게라도 전송됩니다.
- 이미 보낸 날에 늦게 도착한 예약 실행은 중복 방지 가드(`.github/scripts/run_guard.py`)가 자동으로 **취소**합니다.
  Actions 화면에는 회색 '취소됨'으로 표시되며, 정상적인 동작입니다.

---

> ⚠️ 이 설정은 **중복 방지 가드가 main 브랜치에 병합된 뒤에** 하세요. 병합 전에 연결하면 같은 뉴스가 두 번 올 수 있습니다.

## 1단계. GitHub 토큰 만들기 (5분)

1. GitHub에 로그인한 뒤 **Settings → Developer settings → Personal access tokens → Fine-grained tokens**로 이동합니다.
   (바로가기: https://github.com/settings/personal-access-tokens/new)
2. 다음과 같이 입력합니다.
   - **Token name**: `news-bot-scheduler`
   - **Expiration**: 가능한 한 길게 설정합니다. 만료일은 달력에 꼭 적어 두세요. 만료되면 외부 실행이 멈추고, 예비용 예약 실행으로만 늦게 전송됩니다.
   - **Repository access**: `Only select repositories` → `shway81-droid/news`만 선택합니다.
   - **Permissions → Repository permissions → Actions**: `Read and write`
     (다른 권한은 건드리지 않습니다. Metadata: Read-only는 자동으로 들어갑니다.)
3. **Generate token**을 누르고, 나타난 토큰(`github_pat_...`)을 복사해 둡니다. 이 화면을 닫으면 토큰을 다시 볼 수 없습니다.

> 이 토큰은 이 저장소의 Actions만 실행할 수 있습니다. 코드를 바꾸거나 비밀값(Secrets)을 읽을 수는 없습니다.

---

## 2단계. cron-job.org 작업 4개 등록 (10분)

1. https://cron-job.org 에서 무료로 가입하고 로그인합니다.
2. **Settings**에서 시간대(Timezone)를 **Asia/Seoul**로 바꿉니다.
3. **Create cronjob**을 눌러 아래 표의 작업을 하나씩 만듭니다.

| Title | URL | 실행 시각 |
|---|---|---|
| 뉴스봇-아침브리핑 | `https://api.github.com/repos/shway81-droid/news/actions/workflows/daily_briefing.yml/dispatches` | 매일 06:30 |
| 뉴스봇-테크 | `https://api.github.com/repos/shway81-droid/news/actions/workflows/daily_news.yml/dispatches` | 매일 07:00 |
| 뉴스봇-경제 | `https://api.github.com/repos/shway81-droid/news/actions/workflows/daily_economy_news.yml/dispatches` | 매일 08:00 |
| 뉴스봇-일간지 | `https://api.github.com/repos/shway81-droid/news/actions/workflows/daily_daily_news.yml/dispatches` | 매일 09:00 |

### 작업마다 공통으로 설정할 값

**COMMON 탭**
- **Execution schedule**: `Every day at` → 위 표의 시각을 입력합니다.

**ADVANCED 탭**
- **Request method**: `POST`
- **Headers**: 아래 4줄을 추가합니다. `<토큰>` 자리에는 1단계에서 복사한 값을 넣습니다.

  | Key | Value |
  |---|---|
  | `Authorization` | `Bearer <토큰>` |
  | `Accept` | `application/vnd.github+json` |
  | `X-GitHub-Api-Version` | `2022-11-28` |
  | `Content-Type` | `application/json` |

- **Request body**:
  ```json
  {"ref":"main"}
  ```
- **Treat redirects with HTTP 3xx status code as success**: 끈 상태로 둡니다.

저장하면 끝입니다.

---

## 3단계. 제대로 되는지 확인

1. cron-job.org 작업 목록에서 **TEST RUN**을 누릅니다.
   - 응답이 **`204 No Content`**이면 성공입니다.
   - `401`이 나오면 토큰을 잘못 넣은 것이고, `403`이면 토큰 권한(Actions: Read and write)을 확인해야 하며, `404`면 URL의 파일명이나 저장소 이름을 확인해야 합니다.
2. GitHub 저장소의 **Actions** 탭에서 실행 기록을 봅니다.
   - 오늘 이미 보낸 봇은 **'취소됨'**으로 끝납니다. 중복 방지가 정상 동작한 결과입니다.
   - 아직 보내지 않은 봇은 바로 텔레그램 메시지가 옵니다.
3. 다음 날 아침에 메시지가 정시에 오는지 확인합니다.

---

## 자주 묻는 질문

**Q. 오늘 뉴스를 한 번 더 보내고 싶어요.**
GitHub의 Actions 탭에서 해당 워크플로우를 고르고 **Run workflow**를 누른 뒤,
`오늘 이미 보냈어도 다시 전송`에 체크하고 실행합니다.

**Q. cron-job.org가 하루 실패하면 어떻게 되나요?**
GitHub 예약 실행이 몇 시간 늦게라도 대신 보냅니다. 이미 보낸 날이면 예약 실행은 아무것도 하지 않습니다.

**Q. 토큰이 만료되면요?**
cron-job.org 요청이 `401`로 실패하고, 예비용 예약 실행으로만 늦게 전송됩니다.
1단계를 다시 해서 새 토큰을 만든 뒤, 작업 4개의 `Authorization` 헤더 값을 바꿉니다.
(cron-job.org는 실패가 반복되면 이메일로 알려 줍니다.)

**Q. 전송 시각을 바꾸고 싶어요.**
두 곳을 함께 바꿉니다.
1. cron-job.org 작업의 실행 시각
2. 해당 워크플로우 파일의 `SLOT_KST` 값 (예: `'06:30'`)

`SLOT_KST`는 "어느 시각부터를 오늘 몫으로 볼지" 정하는 기준이므로 반드시 함께 바꿔야 합니다.
