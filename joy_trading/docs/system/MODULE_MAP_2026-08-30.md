# MODULE_MAP_2026-08-30.md

JoyTrading 모듈 리팩터링의 모듈 지도. 이 문서는 `Justice4Freedom` 저장소 안에서
새로 구축을 시작한 시점(2026-08-30)의 스냅샷이다.

## 1. 배경

원래 작업 지시는 `C:\RICH4FREE\JoyTrading\joy_trading\...` 경로의 기존 프로젝트를
전제로, 이미 완료된 1~3단계 위에서 4단계(data_pipeline)를 잇는 것이었다. 그러나 이
세션이 접근 가능한 저장소(`handj957/Justice4Freedom`)에는 해당 프로젝트, 문서,
`tools/selfcheck.py`, 이전 단계 모듈이 전혀 존재하지 않았다 (git 이력 전체 검색으로
확인). 사용자 확인 결과 "이 저장소 안에서 새로 시작"하기로 결정했다.

따라서 이 문서의 "4장"은 원 지시서가 참조한 4단계(data_pipeline)의 **통과 기준만**
그대로 채택하고, 1~3단계는 이 저장소에 존재하지 않으므로 다루지 않는다.

## 2. 범위 축소 (정직하게 기록)

원 지시서는 다음을 전제했으나, 이 세션에서는 그대로 재현할 수 없었다:

- **41개 심볼, 371.8MB 데이터** — 이 저장소에는 사전 수집된 시장 데이터가 없다.
  새로 구축했으므로 데이터는 0건에서 시작한다.
- **야후 파이낸스(주식) 소스** — 이 환경에는 `yfinance`/`pandas` 가 설치되어 있지
  않고, 이 저장소는 애초에 주식이 아니라 암호화폐(바이낸스) 트레이딩 코드
  (`Kronos_Aegis`, `Kronos_Stormbreaker`)만 담고 있다. 따라서 이번 data_pipeline은
  **암호화폐(바이낸스)만** 다루며, "야후 분봉 60일 한계 · 주식 4h 세션 불일치"는
  이 빌드에는 해당하지 않는다.
- **바이낸스 실제 네트워크 접근** — 이 실행 환경의 아웃바운드 프록시에서 바이낸스
  공개 API가 `HTTP 451`(지역 제한)로 차단된다. `fetch_binance.py` 는 이를 SKIP으로
  정직하게 보고하도록 설계했다 (§0 참고, 0으로 채우지 않음).

## 3-0. 모듈 구성 (strategy / risk / execution — 1~3단계, 2026-08-30 추가)

"저장소에 빠진 것들을 채워달라"는 요청에 따라, data_pipeline만 있고 나머지가 없던
공백을 같은 원칙(조회·계산 전용, standalone 실행, self-test)으로 채웠다. 자세한 기록은
`MODULE_REFACTOR_LOG.md` §7 참고.

| 파일 | 역할 |
|---|---|
| `strategy/sma_cross.py` | SMA 교차 신호 생성 (순수 계산) |
| `risk/position_sizing.py` | 고정비율 포지션 사이징 + 노출 한도 검사 |
| `execution/order_intent.py` | 주문 의도 생성 — **dry-run 전용, 실거래소 호출 없음** |

## 3. 모듈 구성 (data_pipeline)

| 파일 | 역할 |
|---|---|
| `data_pipeline/models.py` | Bar 데이터 모델, 타임프레임 정의 |
| `data_pipeline/storage.py` | CSV 기반 시계열 저장 (병합-쓰기 시 중복 제거) |
| `data_pipeline/timestamp_rules.py` | 타임스탬프 규약 검증 (UTC epoch, 정렬, 단조증가, 미래시각 금지) |
| `data_pipeline/resample.py` | 1분봉 → 상위 TF 리샘플 (UTC 앵커링으로 봉 경계 버그 수정) |
| `data_pipeline/dedup.py` | 중복 제거 + 저장소 전체 중복 스캔 |
| `data_pipeline/watchlist.py` | 워치리스트 대조 (사(死)데이터, 신규 심볼 지연 탐지) |
| `data_pipeline/fetch_binance.py` | 바이낸스 공개 klines 조회 전용(GET) 수집기 |
| `data_pipeline/store_integrity.py` | 4장 통과 기준을 실제로 실행하는 전수 검사 |

8개 파일 모두 `python -m data_pipeline.<name>` 으로 단독 실행 가능하다.

## 4. 통과 기준 (원 지시서 승계)

data_pipeline 모듈은 다음 두 조건을 모두 만족해야 통과다:

1. **전 시장·전 TF 중복 0** — `data_pipeline/dedup.py::cross_scan_duplicates()` 가
   저장소의 모든 (market, symbol, timeframe) 조합을 스캔했을 때 중복 타임스탬프가
   0건이어야 한다.
2. **타임스탬프 규약 위반 0** — `data_pipeline/timestamp_rules.py::validate_timestamps()`
   가 모든 시리즈에 대해 위반 0건을 반환해야 한다 (정렬 불일치, 미래 시각, 중복,
   역순 포함).

`data_pipeline/store_integrity.py` 가 이 두 조건을 하나의 읽기 전용 검사로 실행한다.
저장소가 비어 있으면(이 환경처럼 네트워크가 막혀 실제 데이터가 없으면) PASS가 아니라
SKIP으로 보고한다 — "검사할 게 없다"와 "검사했더니 통과했다"는 다른 사실이기 때문이다.

## 5. 알려진 결함 처리 현황

| 결함 | 상태 |
|---|---|
| 리샘플 TF 봉 경계 어긋남 | **수정** — `resample.bucket_start()` 를 UTC epoch 고정 앵커(`ts - ts % tf_seconds`)로 구현, self-test로 비정렬 시작점에서도 올바른 경계로 떨어짐을 검증 |
| 야후 분봉 60일 한계 / 주식 4h 세션 불일치 | **해당 없음** — 이번 빌드는 암호화폐(바이낸스)만 다룸 (§2 범위 축소 참고) |
| 워치리스트 밖 사(死)데이터 | **탐지 구현** — `watchlist.dead_symbols()`. 자동 삭제는 하지 않고 보고만 함 (조회 전용 원칙) |
| 신규 심볼 하루 뒤처짐 | **탐지 구현** — `watchlist.lagging_new_symbols()`. grace_hours 초과 시 지연 시간을 명시해 보고 |

## 6. 모듈 구성 (indicators — 5단계, 2026-08-31 추가)

원 지시서는 5단계(indicators)로 33개 파일을 전제했으나, 이 저장소는 §1~§2에서
기록한 대로 사전 데이터·이전 단계 코드가 전혀 없는 상태에서 새로 시작했으므로
그 규모를 그대로 재현하지 않는다. 대신 `data_pipeline.models.Bar` 시계열 위에서
동작하는, 실제로 쓰이는 지표 계산을 같은 원칙(조회·계산 전용, standalone 실행,
self-test)으로 구현했다. 자세한 기록은 `MODULE_REFACTOR_LOG.md` §9 참고.

| 파일 | 역할 |
|---|---|
| `indicators/_common.py` | 단일 시리즈·오름차순 정렬 검증 (공유 헬퍼, selfcheck 미등록 — `data_pipeline/selfcheck_util.py`와 동일한 이유) |
| `indicators/moving_average.py` | SMA, EMA |
| `indicators/momentum.py` | RSI(Wilder), MACD(EMA 기반, 시그널선 포함) |
| `indicators/volatility.py` | ATR(Wilder), 볼린저 밴드 |

`_common.py`를 제외한 3개 파일 모두 `python -m indicators.<name>` 으로 단독
실행 가능하며 `tools/selfcheck.py` 의 `MODULES` 에 등록되어 있다.

## 7. 모듈 구성 (strategy_core / market_regime — 6단계, 2026-08-31 추가)

원 지시서는 6단계에 36개 파일(strategy_core + market_regime 합산)을 전제했으나,
§1~§2, §6과 같은 이유로 이 저장소는 그 규모를 재현하지 않는다. 대신
`indicators/` 위에서 실제로 신호 품질을 개선하는 두 계층 — 시장 상태(레짐)
분류와 그 레짐/보조 지표로 전략 신호를 걸러내는 합성 계층 — 을 같은 원칙으로
구현했다. 자세한 기록은 `MODULE_REFACTOR_LOG.md` §10 참고.

| 파일 | 역할 |
|---|---|
| `market_regime/volatility_regime.py` | ATR 대 자기 자신의 이동평균 비율로 LOW/NORMAL/HIGH 변동성 분류 |
| `market_regime/trend_regime.py` | fast/slow SMA 스프레드로 TREND_UP/TREND_DOWN/RANGING 분류 |
| `strategy_core/rsi_confirmation.py` | RSI로 `strategy.sma_cross` 신호를 확인 — 과매수 상태의 BUY, 과매도 상태의 SELL을 HOLD로 강등 |
| `strategy_core/regime_gate.py` | 변동성 HIGH/UNKNOWN 구간과 추세 역행 신호를 HOLD로 차단 |

4개 파일 모두 `python -m <package>.<name>` 으로 단독 실행 가능하며
`tools/selfcheck.py` 의 `MODULES` 에 등록되어 있다. `market_regime` 두 모듈은
`indicators/`만 의존하고, `strategy_core` 두 모듈은 `strategy/sma_cross.py`
신호를 입력으로 받아 걸러낼 뿐 신호를 새로 만들지 않는다 (순수 계산, 조회·쓰기
없음 원칙 유지).
