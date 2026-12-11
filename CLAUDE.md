# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

텔레그램 뉴스봇 - RSS 피드와 네이버 뉴스에서 뉴스를 수집하여 Groq AI로 선별/요약 후 텔레그램으로 전송하는 자동화 시스템

## 실행 명령어

```bash
# 의존성 설치
pip install -r requirements.txt

# 테크 뉴스봇 실행 (RSS 피드 + AI 선별)
python main.py

# 경제 뉴스봇 실행 (네이버 경제지 10개 크롤링)
python main_economy.py

# 일간지 뉴스봇 실행 (네이버 일간지 10개 크롤링)
python main_daily.py

# 아침 브리핑 봇 실행 (미국 증시 + 주요뉴스 TOP3)
python main_briefing.py

# 개별 모듈 테스트
python rss_fetcher.py      # RSS 수집 테스트
python naver_crawler.py    # 네이버 크롤링 테스트
python stock_fetcher.py    # 주가지수 수집 테스트
python naver_news.py       # 네이버 뉴스 검색 테스트 (프록시)
python telegram_sender.py  # 텔레그램 메시지 포맷 테스트
```

## 환경 변수

```bash
export TELEGRAM_BOT_TOKEN="your_bot_token"
export TELEGRAM_CHAT_ID="your_chat_id"
export GROQ_API_KEY="your_groq_api_key"  # 무료 API
```

## 아키텍처

네 개의 독립적인 봇 (뉴스봇 3 + 아침 브리핑 1):

### 1. 테크 뉴스봇 (`main.py`)
```
RSS 피드 → rss_fetcher.py → news_ranker.py (Groq AI) → telegram_sender.py
```
- 여러 RSS 피드에서 뉴스 수집 (최근 48시간 내, `config.HOURS_LIMIT`)
- Groq AI(`openai/gpt-oss-120b`, `config.GROQ_MODEL`)로 중요도 평가 및 요약
- 출처별 1개씩 선택 후 AI타임스에서 추가 채움 (총 10개, `config.NEWS_COUNT`)

### 2. 경제 뉴스봇 (`main_economy.py`)
```
네이버 뉴스 → naver_crawler.py → telegram_sender.py
```
- 네이버 경제지 페이지에서 헤드라인 크롤링
- 경제지 10개 각각 최신 기사 1개씩 수집

### 3. 일간지 뉴스봇 (`main_daily.py`)
```
네이버 뉴스 → naver_crawler.py → telegram_sender.py
```
- 네이버 일간지 페이지에서 헤드라인 크롤링
- 주요 일간지 10개 각각 최신 기사 1개씩 수집

### 4. 아침 브리핑 봇 (`main_briefing.py`)
```
stock_fetcher.py (Stooq/Yahoo)                                   ┐
                                                                 ├→ telegram_sender.py (한 메시지로 묶음)
naver_news.py + rss_fetcher.py → news_ranker.py (Groq AI, TOP3)  ┘
```
- 미국 증시(나스닥·S&P500) 전일 종가 및 등락 — API 키 불필요
- 주요 뉴스 TOP3 — 네이버 뉴스(프록시) + 기존 RSS 후보 풀을 Groq로 선별/요약 (`summarize_top_news()`)
- 두 정보를 하나의 텔레그램 메시지로 묶어 매일 06:30 KST 전송
- 일부 항목 수집에 실패해도 나머지는 전송 (부분 실패 허용)

> k-skill 프록시(`KSKILL_PROXY_BASE_URL`, 기본 `https://k-skill-proxy.nomadamas.org`)는
> 네이버 뉴스 OpenAPI를 대신 호출해주므로 개별 API 키 발급이 필요 없다.

## 실행 스케줄 (GitHub Actions)

GitHub `schedule`은 몇 시간씩 지연되므로(2026-12 기준 5~24시간) **정시 실행은 Claude 예약 작업이
각 슬롯 3분 전에 `repository_dispatch` 이벤트를 보내는 방식**으로 했다.

> 2026-12-11: 뉴스는 Gmail로 받기로 바꿔 텔레그램 발송을 멈췄다. Claude 예약 작업 4개는 꺼졌고,
> 워크플로우의 예비용 `schedule`(cron)도 지웠다. 다시 쓰려면 `repository_dispatch`나 Run workflow로 수동 실행한다.
(Claude GitHub 앱은 Actions 권한이 없어 `workflow_dispatch`는 403 → contents 권한으로 되는 `repository_dispatch` 사용)

```bash
gh api -X POST repos/shway81-droid/news/dispatches -f event_type=send-briefing
```

| 워크플로우 | 전송 시각 (KST, `SLOT_KST`) | `event_type` | Claude 예약 작업 실행 |
|---|---|---|---|
| `daily_briefing.yml` | 06:30 | `send-briefing` | 06:27 |
| `daily_news.yml` | 07:00 | `send-tech-news` | 06:57 |
| `daily_economy_news.yml` | 08:00 | `send-economy-news` | 07:57 |
| `daily_daily_news.yml` | 09:00 | `send-daily-news` | 08:57 |

외부 스케줄러(cron-job.org)로 바꾸려면 `docs/external-scheduler.md` 참고.

- 중복 방지: 각 워크플로우 첫 단계의 `.github/scripts/run_guard.py`가 이번 슬롯(`SLOT_KST` 5분 전부터) 이후
  같은 워크플로우의 성공한 실행이 있으면 자기 실행을 취소한다(건너뛴 실행은 '취소됨'으로 남음).
- `concurrency`로 같은 워크플로우는 한 번에 하나씩만 실행된다.
- 수동 재전송: Run workflow에서 `force` 체크.
- 전송 시각 변경 시 예약 작업 시각과 워크플로우의 `SLOT_KST`를 함께 바꾼다.

## 주요 모듈

| 파일 | 역할 |
|------|------|
| `config.py` | RSS 피드 목록, 환경변수, 설정값 (`NEWS_COUNT`, `HOURS_LIMIT`) |
| `rss_fetcher.py` | RSS 파싱 및 시간 필터링 (`fetch_all_feeds()`) |
| `naver_crawler.py` | 네이버 언론사별 헤드라인 크롤링 (`fetch_economy_headlines()`, `fetch_daily_headlines()`) |
| `stock_fetcher.py` | 주가지수 수집 (`fetch_indices()`) — Stooq, Yahoo 폴백 |
| `naver_news.py` | 네이버 뉴스 검색 (`fetch_top_news()`) — k-skill 프록시, 키 불필요 |
| `news_ranker.py` | Groq API로 뉴스 선별/요약 (`rank_and_summarize_news()`, `summarize_top_news()`) |
| `telegram_sender.py` | 텔레그램 메시지 포맷팅 및 전송 (`send_news_to_telegram()`, `send_economy_only_to_telegram()`, `send_daily_only_to_telegram()`, `send_briefing_to_telegram()`) |

## RSS 피드 추가 방법

`config.py`의 `RSS_FEEDS` 배열에 추가:
```python
{"name": "피드명", "url": "RSS URL"}
```

## 네이버 언론사 추가 방법

`naver_crawler.py`에서:
1. `PRESS_CODES` 딕셔너리에 언론사 코드 매핑 추가 (코드는 네이버 미디어 URL에서 확인)
2. `TARGET_ECONOMY` 또는 `TARGET_DAILY` 리스트에 코드 추가

네이버 언론사 URL 형식: `https://media.naver.com/press/{언론사코드}/newspaper`
