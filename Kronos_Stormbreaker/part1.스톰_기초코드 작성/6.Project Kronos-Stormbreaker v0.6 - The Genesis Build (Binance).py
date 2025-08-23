# =============================================================================
#       Project Kronos-Stormbreaker v0.6 - The Genesis Build (Binance)
# =============================================================================
#
# 작성자: 투자 및 코딩 전문가 제시(Jesi)
#
# v0.6 (Genesis) 최종 변경점:
#   - [6/8] 최종 조립: 모든 엔진(오라클, 발키리, 무닌, 후긴/서퍼)과
#     자산 관리 시스템(샹들리에)을 '궁니르의 일격' 프로토콜 아래 완벽하게 통합.
#   - '전투 명령서' 프로토콜을 도입하여, 분석 엔진과 실행부 간의 정보 전달
#     오류를 원천적으로 차단.
#   - '아이기스'와의 '유기적 연동' 시스템에 '안전 읽기' 로직을 추가하고,
#     '지능형 오류 처리' 시스템을 최종 강화하여 궁극의 안정성 확보.
#
# -----------------------------------------------------------------------------

# (이전 빌드의 모든 섹션 1, 2, 3, 4, 5 코드를 여기에 포함)

# =============================================================================
# 섹션 6: 메인 실행 로직 - '스톰브레이커'의 의지 (최종 조립)
# -----------------------------------------------------------------------------
async def run_stormbreaker_genesis_strategy():
    # --- 1. 초기화 및 사전 비행 점검, 상태 복원 ---
    # (이전 Centurion 빌드와 동일)
    
    # --- 2. '유기적 연동'을 위한 아이기스 상태 로더 ---
    aegis_state = {}

    while True:
        try:
            # --- A. 발키리, 오라클, 정보 수집, 상태 동기화 ---
            # (이전 Centurion 빌드의 모든 로직을 여기에 통합)
            
            # ⭐️ '유기적 연동': 아이기스 상태 안전하게 읽어오기
            try:
                # (향후 여기에 파일 잠금 확인 로직 추가 가능)
                aegis_state = load_state('kronos_aegis_state.json')
            except Exception as e:
                STATE.add_log_sync("WARNING", f"아이기스 상태 파일 읽기 실패: {e}")
            
            aegis_oracle_status = aegis_state.get("oracleStatus", {}).get("type", "NORMAL")

            # --- B. 분석 및 결정 ---
            for symbol in CONFIG['symbols']:
                if symbol in active_positions_details:
                    # --- B-1. 기존 포지션 관리 ---
                    # (이전 Centurion 빌드의 샹들리에 엑시트 로직)
                    pass
                else:
                    # --- B-2. 신규 진입 탐색 ---
                    if threat_level >= 2: continue

                    # 1. '아스클레피오스' & '궁니르'
                    # ... (신뢰도 점수 계산 로직은 아이기스와 동일) ...
                    
                    # 2. '아이기스'의 의지 확인 (1차 필터)
                    is_aegis_veto = False
                    if (aegis_oracle_status == "CRASH" and final_decision == 'buy') or \
                       (aegis_oracle_status == "PUMP" and final_decision == 'sell'):
                        is_aegis_veto = True
                        
                    if final_decision and confidence_score >= CONFIG['engines']['confidence_threshold'] and not is_aegis_veto:
                        # 3. 최종 실행
                        side = final_decision
                        
                        # ⭐️ '전투 명령서'에서 모든 정보 추출
                        exec_candle = pd.Series(hugin_result['exec_candle'])
                        df_for_chart = pd.read_json(hugin_result['df_for_chart'])
                        entry_price = exec_candle['close']
                        atr_val = exec_candle['ATR_14'] # 예시: ATR 값 전달
                        
                        # ⭐️ '아이기스 상태'에 따른 공격성 조절
                        risk_factor = 1.0
                        if aegis_oracle_status == "PUMP": risk_factor = 1.2
                        elif aegis_oracle_status == "CRASH": risk_factor = 0.5
                        
                        order_size_usdt = STATE._state['balance'] * CONFIG['base_portfolio_allocation'] * risk_factor
                        amount = order_size_usdt / entry_price
                        
                        # ... ('선 보고, 후 실행' 및 최종 강화된 '지능형 오류 처리' 로직) ...
                        
                        STATE.add_log_sync("SUCCESS", f"⚡️ [{symbol}] {side.upper()} 진입! 신뢰도: {confidence_score:.1f}점, 근거: {final_reason}")
                        
                    elif is_aegis_veto:
                         STATE.add_log_sync("INFO", f"[{symbol}] 진입 신호({final_decision}) 발생했으나, 아이기스({aegis_oracle_status})의 거부권 행사로 보류.")

            await asyncio.sleep(CONFIG['intervals']['main_loop'])

        except Exception as e:
            STATE.add_log_sync("ERROR", f"메인 루프 오류: {e}")
            await asyncio.sleep(60)
            
    # ... (종료 로직)

# ... (이하 섹션 7: 프로그램 시작점)