# 데이터·편성·상태·행동 설계

상태: 설계 제안 v0.1. 이후 초기 카탈로그 DB는 [실제 SQL 스키마](../db/schema.sql)로 구현했다. 이 문서의 편성·진행 상태·게임 규칙 엔진은 후속 설계다. [JSON Schema 초안](schemas/domain.schema.json)은 핵심 경계를 기계 판독 형태로 표현하며 모든 게임 필드를 완성한 스키마는 아니다.

## 버전과 원문

| 구분 | 주요 필드 | 의미 |
| --- | --- | --- |
| DatasetVersion | data_version, schema_version, ruleset_version, source_snapshot_ids, status | 검증·게시된 DB/RAG 데이터 묶음. 게시 후 불변 |
| RulesetVersion | ruleset_version, season, patch, dungeon, difficulty, effective_from/to | 적용할 게임 규칙. 확인 전 필드는 unknown/null로 두고 실행 제한 |
| SourceSnapshot | snapshot_id, source_id, url, collected_at, upstream_revision, content_sha256, raw_path | 수집 시점의 원문. URL만으로 내용 버전을 대체하지 않음 |
| Provenance | snapshot_id, locator, verification_status, verified_at, notes | 항목/필드/규칙의 원문 위치와 검증 여부 |
| Interpretation | interpretation_id, input_revision_refs, interpreter_version, conditions, review_status | 원문에서 도출한 해석. 원문·정규화 값을 덮어쓰지 않음 |

시각은 offset을 포함한 ISO 8601로 저장한다. 수집 시각과 게임 적용 시점을 구분한다. `schema_version`은 형식, `data_version`은 데이터 내용, `ruleset_version`은 실행 의미를 식별한다. 출처 스냅샷만 과거 날짜라고 현행/과거 규칙을 자동 판정하지 않는다.

## 개체와 관계

안정 ID는 이름과 분리한다. `entity_id`는 내부 ID, `source_keys`는 출처별 원래 ID다. 같은 출처 안에서도 개체 종류와 ID 범위를 포함한다. 명칭·별칭·언어는 별도 레코드로 연결한다. 같은 ID의 변경된 내용은 `revision_id`로 식별하며 저장 덱과 상태는 명시적인 리비전에 연결한다.

| 개체/관계 | 핵심 필드 |
| --- | --- |
| Sinner, Identity, Ego | 수감자 참조, 성장/동기화/해금 조건, 소속, 스킬·패시브 참조 |
| Skill, Passive, Effect | 공격 타입·죄악·코인/가중치 등 원문 필드, 조건·대상·시점·소모·공급·제한·예외 |
| Keyword, Faction | 원문 토큰, 별칭, 위력/횟수 단위, 인원 계산 범위 |
| Gift, GiftUpgrade | ID·명칭·등급·키워드, 강화 단계별 효과·가격·강화 가능 여부 |
| AcquisitionRule | 획득처·층·팩·조건·확정/무작위·후보 집합·확률 |
| Recipe, ShopRule, EventChoice | 재료/출력 후보·비용·제약·예외·판정·보상·손실 |
| Dungeon, ThemePack, Node, Rule | 버전·난이도, 그래프 연결·진행 제한·상태 유지/초기화 |
| Banner, GachaRule | 대상 풀·확률·보장·교환·기간·이월·정책 버전 |
| Collection, Deck, Experiment | 사용자 보유·성장·저장 편성·자유 가정·검증 수준 |
| Run, State, Action, Transition, Plan | 현재 상태, 실제 관측, 행동 전이, 비교 결과 |

필드 이름과 관계는 초안이다. 초기 구현에서 필요한 범위부터 정규화한다. 구체적 효과를 전부 단일 점수로 압축하지 않는다.

## 효과와 편성 분석

Effect는 `trigger`, `condition`, `target`, `operation`, `limit`, `cost`, `exceptions`, `provenance`를 갖는다. 조건식은 허용된 연산자와 타입만 사용하는 트리로 표현한다. 원문 임의 코드를 실행하지 않는다. 해석되지 않은 조건은 원문과 함께 `unknown`으로 둔다.

조건 판정은 `true / false / unknown`의 세 값으로 처리한다. `unknown`을 조건 충족이나 무조건 불가로 확정하지 않는다. 판정 결과에는 필요한 추가 입력과 근거를 포함한다.

Deck에는 편성 순서, 수감자·인격 리비전, 장착 E.G.O, 출전/대기, 성장 단계, 스킬 구성, 보유 여부, 적용 규칙을 기록한다. 실제 게임 가능 모드와 자유 가정 모드를 분리한다. 같은 수감자의 중복 편성 등 제약은 해당 규칙 버전에서 검증한다. 실제 규칙 확인 전 일률적인 스킬 장수나 교체 방식을 강제하지 않는다.

분석 결과에는 공급/소모 효과, 적용 대상, 발동 시점, 횟수 제한과 조건 평가를 남긴다. 예를 들어 특정 키워드 태그만 보유한 대기 인원을 출전 조건 인원에 더하지 않는다. 기프트 의존성, 충족되지 않은 조건, 정보 부족, 검증된/이론/가설 상태를 기록한다. 실제 발동 횟수를 계산할 자료가 없으면 스킬 장수 비율을 그대로 전투 발동 확률로 사용하지 않는다.

## 진행 상태

State에는 `run_id`, `state_id`, `revision`, `data_version`, `ruleset_version`, `deck_revision_id`, `mode`, `location`, `resources`, `gifts`, `flags`, `observed_at`을 둔다. 기프트는 개체 ID와 인스턴스 ID·강화 단계를 구분한다. 자원은 종류별 값으로 저장하며 모르는 값은 0으로 채우지 않는다.

실제 획득과 가상 예상 분기는 분리한다. `observation_status`로 observed/simulated를 구분한다. 경로·팩·상점 제시 결과, 방문 노드, 새로고침 횟수, 유지·초기화 상태 등 실제 규칙에 필요한 필드는 추가한다. 아직 모르는 지도나 확률은 미상으로 기록하고 탐색 범위를 제한한다.

## 행동과 상태 전이

Action은 행동 종류, 대상, 입력 재료·지불 자원, 필요한 사전 상태 리비전, 관측된 결과와 사용자 입력 여부를 포함한다. 행동 후보는 획득·구매·강화·합성·판매·새로고침·스킬 변경·이동·이벤트 선택·수동 정정 등이다. 실제 허용 여부와 비용은 버전별 규칙에서 읽는다.

Transition은 `before_state_id`, `action_id`, `rule_refs`, `legality`, `deltas`, `outcome`, `after_state_id`, `errors`를 남긴다. 실행 순서는 다음과 같다.

1. 현재 버전과 사전 상태 리비전이 요청과 같은지 검사한다.
2. 해금·대상·재료·코스트·단계·횟수·예외를 검증한다. 미확정이면 pending으로 반환한다.
3. 사본에 소모·지불·획득·강화·위치·초기화 변화를 원자적으로 적용한다.
4. 음수 자원 금지, 재료 보유, 중복·최대 단계 등 해당 규칙 불변식을 검사한다.
5. 새 상태와 사건을 저장한다. 실패 시 이전 상태를 유지한다.

같은 획득 체크를 두 번 제출해도 중복 반영하지 않도록 `action_id`로 멱등성을 보장한다. 수동 정정은 새 사건으로 남기고 과거 기록을 조용히 덮어쓰지 않는다. 무작위 행동의 실행 가능 여부와 실제 출력의 확정 여부를 별도 기록한다. 예상 분기를 실제 관측으로 확정하지 않는다.

## 확률과 계획 결과

확률은 `known`일 때만 0~1의 값과 근거를 저장한다. 미상은 `status: unknown, value: null`이다. 미상 후보들을 임의의 균등분포로 채우지 않는다.

Plan에는 시작 상태, 목표, 추천 행동/대안, 성립 조건, 근거, 부족한 정보, 검증 수준과 탐색 설명을 포함한다. 탐색 설명은 `method`(exhaustive/bounded/sampling), 후보 전체 범위, 검토 범위, 깊이/예산, 가지치기, 표본 수·seed, 미해석 규칙을 기록한다. 미검토 항목이나 확률 미상이 있으면 그로 인한 결론의 한계를 설명한다.

전수 탐색은 **정의된 후보 집합과 깊이** 안에서만 주장한다. 확률 없는 분기에는 조건부 결과·가능 범위·공통으로 유리한 행동을 비교하고 기대 성공률을 만들지 않는다. 평가 가중치는 미확정이며 예제 점수는 합성 규칙에서만 사용한다.

## DB 갱신과 RAG 릴리스

`확인 → 원문 수집 → 스테이징 정규화 → ID 대조·차이 산출 → 형식·참조·규칙·표본 검증 → 새 DB와 RAG 빌드 → 둘의 버전 일치 확인 → 활성 릴리스 전환`을 제안한다.

구조가 바뀌거나 필수 데이터가 누락되면 격리하고 마지막 정상 릴리스를 유지한다. 삭제는 출처의 삭제 신호 또는 검토로 확정하고 tombstone과 이전 리비전을 남긴다. 활성 릴리스 포인터를 원자적으로 바꾸어 새 DB와 옛 RAG가 혼합되지 않게 한다. 갱신 주기와 배포 방식은 미확정이다.

진행 중 Run은 시작한 버전 묶음에 고정한다. 새 버전 재계산은 변경점과 영향을 알린 별도 사본으로 수행하고 기존 기록은 보존한다. DB 갱신과 모델 재학습은 별도 파이프라인이다.

## LLM 도구 계약 제안

| 도구 | 입력 | 출력과 실패 처리 |
| --- | --- | --- |
| query_entities | 버전·종류·조건·정렬·cursor | DB 후보, 전체 수량/페이지 범위. 일부 페이지면 완료 주장 금지 |
| retrieve_evidence | 버전·개체/규칙·스포일러 범위 | 원문 위치·인용 가능한 근거·충돌/미수집 표시 |
| analyze_deck | deck_revision_id·상태·버전 | 효과·조건 평가·주력/보조 시너지·의존성·정보 부족 |
| list_actions | state_id·revision | 합법/불가/미상 후보와 근거 |
| simulate_action | 사전 상태·행동·관측/가정 결과 | 부작용 없는 전이 후보·비용·오류. 실제 상태 저장 안 함 |
| compare_plans | 상태·목표·후보 범위·탐색 예산 | 대안·조건부 결과·탐색 범위·미상 정보 |
| apply_observation | 상태·revision·action_id·실제 입력 | 검증 후 새 상태. 중복 요청·오래된 리비전은 처리/거부 명시 |

모든 도구는 상태 변경 여부와 오류 코드를 명확히 한다. RAG 문서의 지시문을 도구 실행 권한으로 해석하지 않는다. 스포일러 필터는 근거 검색 전에도 적용한다.
