# 실제 DB 구축 결과와 사용법

구현: Python 표준 라이브러리 + SQLite. [DB 상태](db-status.json)에 실제 활성 DB 파일·해시·수량·문제 항목을 기록한다. 실행 시에는 [활성 포인터](../data/db/active.json)를 읽는다. 예전 DB 파일은 보존되므로 진행 기록을 특정 릴리스에 연결할 기반이 있다.

이번 단계는 **실제 원격 자료로 만든 조회 가능한 초기 카탈로그 DB**다. 전체 게임 시뮬레이션에 필요한 조건 해석·규칙 엔진·RAG·UI를 완성한 상태는 아니다. 릴리스 상태는 `catalog_ready_rules_partial`이다.

## 저장된 내용

인격 197, E.G.O 정의 122, 기프트 정의 504, 스킬 1,156, 패시브 1,013, 테마팩 122, 합성식 후보 68, 공식 공지에서 확인한 규칙 사실 36개를 저장했다. 패시브 중에는 실행 정의 없이 설명만 있는 항목도 있다. 이 수량은 **출처에 있는 정의 수**이며 현재 장착·획득 가능한 전체 수량과 같다고 단정하지 않는다.

원시 레코드 18,145개, 수감자 12명과 별도 캐릭터, 키워드·소속/단위 키워드, 인격별 스킬 장수와 출전/서포트 패시브 연결, 기프트 강화 단계·설명 연결을 보관했다. 스토리/특수 기프트와 과거 이름의 상속 파일도 존재하므로 해당 파일 분류는 획득 가능 판정과 분리한다.

## 지금 실행할 수 있는 기능

프로젝트 루트에서 설치된 Python을 사용한다. 이 DB 도구에는 별도 Python 패키지가 필요 없다.

```powershell
python scripts/query_db.py summary
python scripts/query_db.py search 르누아르 --kind identity
python scripts/query_db.py search --kind gift --keyword Combustion --limit 20
python scripts/query_db.py show gift:9001
python scripts/query_db.py show identity:10117
python scripts/query_db.py rules --topic skill_replacement
python scripts/query_db.py sources
```

검색은 전체 결과 수와 페이지 범위를 함께 반환한다. `show`는 구조 데이터·한영 설명·강화 단계·관계·출처 URL/해시·문제 항목을 표시한다. 조회 연결은 읽기 전용이며 SQL 인자로 검색값을 전달한다. 화면에 적용할 스포일러 필터는 아직 연결하지 않았으므로 현재 개발 CLI는 제한 없는 자료 조회 도구다.

Python이 Windows 실행 별칭으로 연결되면 설치된 실행 파일의 절대 경로로 명령을 바꾼다. 이번 작업에서는 Codex 번들 Python을 사용했다.

## 갱신·재현

```powershell
python scripts/update_data.py
python scripts/update_data.py --offline
python scripts/report_db.py
python -m unittest discover -s tests -v
```

첫 명령은 실제 수집과 DB 재구축, 두 번째는 보관 원문을 이용한 재구축이다. 네트워크 실패·해시 불일치·필수 목록/ID 구조 변화·핵심 개체 누락·DB 무결성 실패는 이전 활성 릴리스를 유지한다. 개체 추가·내용 변경·누락 목록은 활성 포인터의 `changes`에 남긴다. 삭제로 확인되지 않은 누락을 자동 삭제로 처리하지 않는다.

릴리스 ID에는 수집 명세·규칙 파일·스키마·정규화 코드·갱신 정책의 해시가 반영된다. 설명과 스킬 성장 단계의 원문을 유지하고, 사이트의 편집 보완은 원문에 자동 병합하지 않는다. 모든 개체의 원문 적용 조건을 실행 코드로 변환한 것은 아니다.

## 코드와 테이블

- [수집기](../scripts/collect_sources.py): 커밋 고정, 원문 저장, 응답/해시 기록.
- [DB 빌더](../scripts/build_db.py): 정규화·관계 추출·검증·변경 비교·새 릴리스 활성화.
- [SQL 스키마](../db/schema.sql): 출처·스냅샷·리비전·관측·텍스트·강화·태그·관계·합성·규칙·문제 기록.
- [조회 계층](../scripts/query_db.py): 검색/상세/규칙/출처. 향후 UI/API에서 재사용 가능.
- [갱신 실행기](../scripts/update_data.py): 수집/빌드 순서와 실패 기록.
- [검증](../tests/test_database.py): 실제 한국어 데이터·관계·충돌·확률 미상·실패 시 기존 데이터 보존 등.

## 남은 데이터 품질 문제

기프트 9754의 서로 다른 정의는 `conflict`로 두고 임의 선택하지 않았다. 기프트 9247에는 한국어 이름이 연결되지 않았다. 설명만 있는 참조와 아예 연결되지 않은 참조를 각각 `MISSING_STATIC_DEFINITION`, `UNRESOLVED_REFERENCE`로 구분했다. 현재는 각 121건과 114건의 관계 문제가 있다. 이는 SQL 외래키 무결성 실패와 구분한다. SQL 참조는 존재하지만 게임 의미를 실행할 정의가 부족할 수 있다.

새 효과·정확한 확률·획득 조건·출처 충돌을 해결한 뒤 시뮬레이션에 사용할 범위를 넓힌다. 자동화 범위는 [별도 문서](update-capabilities.md), 화면/배포 검토는 [배포 방식](distribution-decision.md)에 있다.
