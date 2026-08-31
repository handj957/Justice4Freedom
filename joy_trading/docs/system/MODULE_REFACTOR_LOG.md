# MODULE_REFACTOR_LOG.md

JoyTrading 모듈 리팩터링 작업 로그. `Justice4Freedom` 저장소(`handj957/Justice4Freedom`)
`claude/joytrading-refactor-stage-4-ulqw5h` 브랜치 기준으로 새로 시작한다.

## §0. 착수 절차

1. 위치 확인: 이 문서(`docs/system/MODULE_REFACTOR_LOG.md`)를 먼저 읽는다.
2. 규격 확인: `docs/system/TECH_DESIGN_SELFCHECK.md` (자가진단 규약),
   `docs/system/MODULE_MAP_2026-08-30.md` (모듈 지도 및 통과 기준).
3. 출발선 확인: `python -X utf8 -m tools.selfcheck` 를 `joy_trading/` 에서 실행한다.
   등록된 모듈 전부가 FAIL 0건이어야 다음 단계로 넘어간다. FAIL이 있으면 그것부터
   원인을 판정한다 (SKIP과 혼동하지 않는다 — TECH_DESIGN_SELFCHECK.md §2).
4. 대상 모듈만 수정한다. 다른 모듈/파일은 건드리지 않는다.
5. 수정한 파일은 `python -m <module>` 로 단독 실행해 확인한다. 메인 전체를 매번
   돌리지 않는다.
6. 자가진단은 조회 전용이다 — 주문, 쓰기(자기 테스트용 임시 파일 제외), 발송 금지.
7. 완료 후 `tools/selfcheck.py` 의 `MODULES` 에 새 모듈을 등록하고 전체 재실행으로
   회귀가 없는지 확인한 뒤, 이 로그에 기록을 남긴다.

### §0-1. 착수 시점 기록 (2026-08-30)

원 작업 지시는 `C:\RICH4FREE\JoyTrading\joy_trading\...` (사용자 로컬 Windows 경로)의
기존 프로젝트에서 이미 완료된 1~3단계를 전제로 4단계(data_pipeline)를 잇는 것이었다.
이 세션은 클라우드 원격 실행 환경이며 로컬 파일시스템에 접근할 수 없고, 세션에 연결된
저장소(`handj957/Justice4Freedom`)에는 해당 프로젝트가 (브랜치·이력 전체를 포함해)
존재하지 않았다. 사용자에게 확인한 결과 "이 저장소 안에서 새로 시작"을 선택했으므로,
아래 §8은 이전 단계의 연속이 아니라 이 저장소 안에서의 **최초 구축**이다. 범위 축소
사유는 `MODULE_MAP_2026-08-30.md` §2에 기록했다.

## §6. 진단 격리 규칙

- `tools/selfcheck.py` 는 각 모듈을 **격리된 서브프로세스**로 실행한다. 한 모듈이
  멈추거나(무한루프), 크래시하거나, import 시점에 예외를 던져도 다른 모듈의 진단
  결과에 영향을 주지 않는다.
- 모듈당 하드 타임아웃 120초. 초과 시 해당 모듈만 FAIL 처리하고 나머지는 계속
  진행한다.
- 판정은 종료 코드로만 한다 (0=PASS, 2=SKIP, 그 외=FAIL). stdout/stderr 파싱으로
  판정을 흔들지 않는다 — 사유 텍스트는 사람이 읽는 부가 정보일 뿐이다.
- 환경/설정 문제(네트워크 불가, 자격증명 없음 등)는 SKIP으로 격리한다. FAIL로
  묶으면 코드 결함과 환경 문제가 뒤섞여 "실패 0"이라는 출발선 자체가 무의미해진다.

## §7. 1~3단계 (strategy / risk / execution) — 이 저장소에서 새로 구축

원 지시서는 1~3단계가 이미 완료되어 있다고 전제했지만, §0-1에서 기록했듯 이 저장소에는
애초에 존재하지 않았다. 사용자가 "저장소에 빠진 것들을 채워달라"고 요청해 2026-08-30에
같은 원칙(조회/계산 전용, standalone 실행, self-test로 실제 결함 패턴 재현)으로 새로
구축했다.

### 1단계 — strategy/ (신호 생성)

- `strategy/sma_cross.py`: `data_pipeline.Bar` 종가 시계열에 대해 SMA(fast)/SMA(slow)
  교차로 BUY/SELL/HOLD 신호를 산출하는 순수 계산 모듈. 데이터 조회·저장을 하지 않는다.
- self-test: 평탄 → 상승 → 하락 형태의 합성 종가로 BUY 1건·SELL 1건이 정확한 지점에서만
  발생함을 검증(더미 반전 계열로는 크로스가 애초에 성립하지 않는다는 점도 확인 후 수정).

### 2단계 — risk/ (포지션 사이징 · 노출 한도)

- `risk/position_sizing.py`: 고정비율(fixed-fractional) 사이징 계산과 최대 노출 한도
  검사. 한도를 넘으면 `RiskLimitExceeded` 를 던질 뿐 자동으로 축소(clamp)하지 않는다 —
  값을 몰래 깎아 "통과"시키지 않는다는 원칙을 그대로 따른다.
- self-test: 사이징 공식 수치 검증 + 잘못된 입력(0 이하 equity, 0/1 초과 risk_pct,
  entry==stop) 거부 + 노출 한도 초과 시 예외 전파 확인.

### 3단계 — execution/ (주문 의도 생성, dry-run 전용)

- `execution/order_intent.py`: 신호(strategy) + 사이징(risk) 결과로 `OrderIntent` 를
  구성·검증한다. **실거래소 클라이언트, API 키, 네트워크 호출이 이 모듈 어디에도 없다** —
  `submit()` 자체가 존재하지 않는다. HOLD 신호나 리스크 한도 초과 시에는 주문 의도를
  아예 만들지 않는다(0으로 채운 더미 주문을 만들지 않음).
- self-test: BUY/SELL 정상 생성, HOLD → None, 리스크 한도 초과 시 예외가 삼켜지지 않고
  전파되는지 확인.

### 등록 및 회귀 확인

`tools/selfcheck.py` 의 `MODULES` 에 3개 모두 등록. 전체 재실행 결과:
**11개 모듈 — PASS 9, SKIP 2(기존과 동일한 네트워크 환경 사유), FAIL 0**, 총 1초 미만.

## §8. 4단계(data_pipeline) 착수 메모 및 완료 기록

### 착수 메모 (2026-08-30)

- 대상: `data_pipeline/` (이 저장소 신규 구축분)
- 통과 기준: 전 시장·전 TF 중복 0, 타임스탬프 규약 위반 0 (`MODULE_MAP_2026-08-30.md` §4)
- 알려진 결함/의심 목록을 확인:
  - 리샘플 TF 봉 경계 어긋남 → 이번 단계에서 수정 대상으로 채택
  - 야후 분봉 60일 한계, 주식 4h 세션 불일치 → 이 빌드는 암호화폐(바이낸스)만
    다루므로 해당 없음으로 기록 (범위 밖, 무시가 아니라 명시적 제외)
  - 워치리스트 밖 사데이터, 신규 심볼 하루 뒤처짐 → 탐지 로직으로 구현 (자동 삭제/
    자동 보정은 하지 않음, 조회 전용 원칙)
- 이 환경의 아웃바운드 프록시는 바이낸스 공개 API를 지역 제한(HTTP 451)으로 차단한다.
  `fetch_binance.py` 는 이를 SKIP으로 보고하도록 설계했고, 그 결과 저장소에 실데이터가
  없으므로 `store_integrity.py` 의 "전 시장·전 TF" 검사도 SKIP으로 보고한다 (빈 저장소를
  0건 통과로 위장하지 않음).

### 완료 기록 (2026-08-30)

- 신규 파일 8개, 모두 `python -m data_pipeline.<name>` 단독 실행 확인 완료:
  `models.py`, `storage.py`, `timestamp_rules.py`, `resample.py`, `dedup.py`,
  `watchlist.py`, `fetch_binance.py`, `store_integrity.py`.
- `tools/selfcheck.py` 의 `MODULES` 에 8개 전부 등록 완료.
- `python -X utf8 -m tools.selfcheck` 실행 결과: **8개 모듈 — PASS 6, SKIP 2, FAIL 0**,
  총 실행 시간 1초 미만(120초 예산 대비 여유 충분).
  - SKIP 2건은 코드 결함이 아니라 환경 문제로 확인:
    - `data_pipeline.fetch_binance` — 이 세션의 아웃바운드 프록시에서 바이낸스가
      HTTP 451(지역 제한)로 차단됨.
    - `data_pipeline.store_integrity` — 위 SKIP의 직접적 결과로 저장소에 스캔할
      데이터가 없음. 데이터가 생기면(다른 네트워크 환경에서 fetch_binance 실행 후)
      이 검사가 실제 중복/타임스탬프 위반을 스캔한다.
- 4단계 통과 기준(전 시장·전 TF 중복 0, 타임스탬프 규약 위반 0)은 **로직 수준에서는
  self-test로 검증됨** (합성 데이터로 중복·위반 케이스를 직접 재현해 탐지 확인).
  단, 실제 라이브 데이터로의 "전수" 검증은 이 환경에서 네트워크가 막혀 있어 수행하지
  못했다 — 이는 SKIP으로 정직하게 남기며, 0건으로 채워 통과 처리하지 않는다.

## §9. 5단계(indicators) 착수 메모 및 완료 기록 (2026-08-31)

### 착수 메모

- 대상: `indicators/` (이 저장소 신규 구축분)
- 원 지시서는 5단계에 33개 파일을 전제했으나, §0-1/§8과 같은 이유로 이 저장소에는
  그 규모의 선행 자산이 없다. `MODULE_MAP_2026-08-30.md` §6에 축소 사유를 기록하고,
  `data_pipeline.models.Bar` 위에서 실제로 쓰이는 지표(이동평균·모멘텀·변동성)
  4개 카테고리를 같은 원칙으로 새로 구축했다.
- `python -X utf8 -m tools.selfcheck` 를 먼저 실행해 출발선을 확인: 11개 모듈
  PASS 9, SKIP 2, FAIL 0 (§8 완료 기록과 동일, 회귀 없음 확인 후 착수).

### 완료 기록

- 신규 파일 4개(`_common.py` 제외 3개가 self-test 대상), 모두
  `python -m indicators.<name>` 단독 실행 확인 완료: `moving_average.py`
  (SMA/EMA), `momentum.py` (RSI/MACD), `volatility.py` (ATR/볼린저 밴드).
  `_common.py`는 검증 헬퍼로 `selfcheck_util.py`와 같은 이유로 미등록.
- 각 모듈은 `strategy/sma_cross.py`와 동일한 계약을 따른다: 단일
  (market, symbol, timeframe) 시리즈, `ts` 오름차순 정렬을 `indicators/_common.py`
  에서 검증하고 위반 시 즉시 `ValueError`. 조회·쓰기·발송 없음, 순수 계산만.
- self-test는 폐쇄형(closed-form) 정답과 대조했다 — 임의 데이터를 넣고 "에러 없이
  숫자가 나왔다"로 넘기지 않았다: 등락폭 0인 평탄 시리즈에서 SMA/EMA/ATR이 정확히
  0 또는 상수로 수렴, 단조 상승/하락 시리즈에서 RSI가 정확히 100/0, 무변동 시리즈에서
  RSI가 50(0/0 정의역 밖이므로 관례상 중립값), 알려진 5개 값 윈도우에서 볼린저 밴드
  표준편차를 손으로 계산한 값과 대조.
  - MACD 자가진단에서 최초 구현은 EMA(period)의 워밍업 구간(`None`)을 시그널선
    EMA에 그대로 흘려보내는 버그가 있었다(`ema()`는 `None`이 섞인 입력을 받지
    못함) — MACD 라인의 정의된 구간만 추려 시그널선 EMA를 계산한 뒤 원래 인덱스로
    다시 매핑하도록 수정하고 self-test로 재현 확인.
  - 첫 버전의 EMA self-test는 "step 이후 충분히 오래 유지되면 EMA가 상수와 정확히
    같아진다"고 기대했으나, EMA는 매 스텝 남은 격차의 `2/(period+1)`만 좁히는
    지수적 근사이므로 유한 구간에서는 정확히 같아지지 않는다(10바 후 오차 약 0.17).
    자가진단이 잘못된 기대치로 실패했음을 확인하고 근접값(tolerance) 비교로 수정.
- `tools/selfcheck.py` 의 `MODULES` 에 3개 전부 등록 완료.
- `python -X utf8 -m tools.selfcheck` 실행 결과: **14개 모듈 — PASS 12, SKIP 2,
  FAIL 0**, 총 실행 시간 약 1.2초 (120초 예산 대비 여유 충분). SKIP 2건은 §8과
  동일한 기존 원인(바이낸스 지역 차단, 그로 인한 빈 저장소)이며 이번 단계로 인한
  회귀가 아니다.
- 남은 범위: 원 지시서의 33개 파일 규모(예: 추가 오실레이터, 거래량 지표, 다중
  타임프레임 정렬)는 이번 단계에 포함하지 않았다 — §6에서와 같이 축소를 정직하게
  기록하며, 필요 시 같은 원칙으로 이어서 확장한다.

## §10. 6단계(strategy_core / market_regime) 착수 메모 및 완료 기록 (2026-08-31)

### 착수 메모

- 대상: `market_regime/`, `strategy_core/` (이 저장소 신규 구축분)
- 원 지시서는 6단계에 36개 파일(strategy_core + market_regime 합산)을 전제했으나,
  §0-1/§8/§9와 같은 이유로 그 규모의 선행 자산이 없다. `MODULE_MAP_2026-08-30.md`
  §7에 축소 사유를 기록하고, `indicators/` 결과물을 실제로 소비하는 레짐 분류
  2개 + 신호 필터 2개를 새로 구축했다.
- `python -X utf8 -m tools.selfcheck` 로 출발선 확인: 14개 모듈 PASS 12, SKIP 2,
  FAIL 0 (§9 완료 기록과 동일, 회귀 없음 확인 후 착수).

### 완료 기록

- 신규 파일 4개, 모두 `python -m <package>.<name>` 단독 실행 확인 완료:
  `market_regime/volatility_regime.py`, `market_regime/trend_regime.py`,
  `strategy_core/rsi_confirmation.py`, `strategy_core/regime_gate.py`.
- self-test는 실제 출력을 먼저 관찰하고 검증했다 — 기대치를 먼저 정해놓고
  통과시키지 않았다:
  - `volatility_regime`의 첫 버전은 "번동성이 잠잠해진 뒤 오래 유지되면 LOW로
    남는다"고 기대했으나, ATR 대 자기 자신의 이동평균 비율은 본질적으로
    평균회귀한다 — 조용한 구간이 baseline 윈도우보다 길게 지속되면 baseline도
    현재 ATR을 따라 0 쪽으로 내려가면서 비율이 다시 1(NORMAL)로 복귀한다.
    self-test가 잘못된 기대치로 실패했음을 실제 수치로 확인하고, LOW 판정을
    "전환 직후의 과도 상태"로 검증하도록 조정했다(§9의 EMA self-test 수정과
    같은 종류의 실수).
  - `trend_regime`은 fast/slow SMA 스프레드가 지속적 추세에서 상수 비율로
    수렴함을 확인 후 통과 — 첫 시도에서 바로 맞았다.
  - `rsi_confirmation`은 급등으로 SMA 교차(BUY)와 RSI 과매수(70 초과)가 같은
    봉에서 동시에 발생하도록 합성 데이터를 구성해, 그 봉에서 반드시 HOLD로
    강등되는지 직접 검증했다(단순히 "에러 없음"이 아니라 특정 봉의 판정을
    확인).
  - `regime_gate`는 파이프라인을 다시 조립하는 대신, (신호, 변동성 레짐, 추세
    레짐) 조합을 직접 구성한 결정표로 9가지 케이스를 전수 검증했다 — 변동성
    HIGH/UNKNOWN은 추세 정합 신호도 차단하고, 추세 역행 신호는 변동성이
    정상이어도 차단되고, HOLD는 어떤 레짐에서도 건드리지 않는다는 것을
    각각 별도 케이스로 확인.
  - 설계상 의도적으로 다르게 처리한 지점 하나를 문서화: `rsi_confirmation`은
    RSI가 아직 정의되지 않은 워밍업 구간을 "미확인"으로 보아 HOLD로 강등하는
    반면, `regime_gate`는 추세 레짐이 UNKNOWN이어도(변동성이 정상이면) 신호를
    통과시킨다 — 전자는 확인 실패, 후자는 "아직 방향 의견 없음"이 RANGING과
    동등하다고 판단했기 때문이며, 코드 안에도 이 차이를 그대로 주석으로
    남겼다.
- `tools/selfcheck.py` 의 `MODULES` 에 4개 전부 등록 완료.
- `python -X utf8 -m tools.selfcheck` 실행 결과: **18개 모듈 — PASS 16, SKIP 2,
  FAIL 0**, 총 실행 시간 약 1.4초. SKIP 2건은 §8/§9와 동일한 기존 원인이며 이번
  단계로 인한 회귀가 아니다.
- 남은 범위: 원 지시서의 36개 파일 규모(예: 추가 레짐 차원 — 유동성/거래량
  레짐, 다중 타임프레임 레짐 합의, 레짐별 파라미터 자동 조정)는 이번 단계에
  포함하지 않았다 — 필요 시 같은 원칙으로 이어서 확장한다.
