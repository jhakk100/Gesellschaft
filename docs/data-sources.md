# 데이터 출처와 XLSM 조사 증거

1차 조사일: 2026-11-30. 아래는 XLSM 저장 데이터의 조사 기록이다. 이후 수행한 원격 응답·최신성·이용 조건 검증과 새 출처는 [2차 출처 확인 결과](source-verification.md)에 정리했다. 이 문서의 '원격 미검증' 표기는 XLSM 조사 당시의 상태다.

## 원본과 추출 방법

- 원본: `../림바시_편성플래너_v2.xlsm`
- 조사 전후 SHA256: `3a057ef352506aaff35bfd327a204542739dc9520f78750053c09697a763d8d7`
- 직접 확인: 36개 시트, 15개 표, 10개 Power Query 연결. 인계값과 일치한다.
- Excel을 실행하지 않고 ZIP/XML 및 저장 값을 읽었다. 원본 수정·매크로 실행·외부 연결 새로고침을 하지 않았다. VBA 전체 정적 분석은 하지 않았다.
- `customXml/item1.xml`의 DataMashup을 base64 디코딩한다. offset 4의 little-endian uint32를 내부 ZIP 길이로 읽고 offset 8부터 ZIP을 연다. `Formulas/Section1.m`이 실제 M 코드다.
- 연결 메타데이터는 `xl/connections.xml`, 시트/표 매핑은 workbook 관계와 각 sheet의 tablePart 관계로 확인했다.

증거: [전체 목록과 해시](evidence/xlsm/manifest.json), [Power Query 코드](evidence/xlsm/raw/Formulas/Section1.m), [연결 XML](evidence/xlsm/raw/xl/connections.xml). 추출기: `../scripts/inspect_workbook.py`.

CSV는 Excel 재계산이나 새로고침 결과가 아닌 파일에 저장된 값이다. 수식·서식·매크로를 재작성하지 않았으며 원본 전체의 대체물이 아니다. CSV를 프로그램으로 읽을 때는 원문 문자열로 처리한다.

## 출처별 연결과 용도

| ID | 실제 출처 | 저장된 쿼리/용도 | 검증 상태 및 주의점 |
| --- | --- | --- | --- |
| SRC-01 | [LimbusDeck 소속](https://limbusdeck.com/ko/database/factions) | `LimbusDeck_소속`, 소속 목록·인원 | M 코드 직접 확인. 웹 UI 선택자에 의존, 원격 미검증 |
| SRC-02 | [LimbusDeck 인격](https://limbusdeck.com/ko/database/identities) | `LimbusDeck_인격`, 이름·키워드 등 | M 코드 직접 확인. 저장 381행에 UI 문구 혼입 |
| SRC-03 | [Wiki Gifts](https://limbuscompany.wiki.gg/wiki/Gifts) | General/Themed/EXTREME/Cursed E G O Gifts | M 코드 직접 확인. `nth-child` 위치 선택자 취약, 네 표를 무조건 합쳐 전체 수량으로 삼지 않음 |
| SRC-04 | [연심 기프트](https://yeon-sim.github.io/gift/) | `연심 기프트 목록`, ID·한글명·링크 | M 코드 직접 확인. 저장 464행, 현행 전체 목록 여부 미검증 |
| SRC-05-EN | [PGGB 영문 JSON](https://raw.githubusercontent.com/PGGB/limbus-company-data/main/Assets/Resources_moved/Localize/en/EN_EGOgift_MirrorDungeon.json) | `게임 한영 기프트 대조`의 id·name | M 코드 직접 확인. 한국어와 inner join하여 한쪽 누락은 결과에서 사라질 수 있음 |
| SRC-05-KR | [PGGB 한국어 JSON](https://raw.githubusercontent.com/PGGB/limbus-company-data/main/Assets/Resources_moved/Localize/kr/KR_EGOgift_MirrorDungeon.json) | 동일 쿼리의 게임 한글명 | 결과 저장 40행. 소스 전체 수량 또는 완전한 대조라고 단정하지 않음 |
| SRC-06 | [monthofjune gifts.json](https://raw.githubusercontent.com/monthofjune/limbus_data/main/gifts.json) | `쿼리1`, id/name/nameKo/keyword/tier/sin/descKo | M 코드 직접 확인. 저장 441행, 내부 키워드가 설명에 포함 |
| SRC-07 | [Pilgrimage of Compassion Theme Pack](https://limbuscompany.wiki.gg/wiki/Pilgrimage_of_Compassion_Theme_Pack) | `연심 DB 보완`의 효과 출처 URL | 표에 직접 기록된 출처. 이 페이지를 읽는 Power Query는 Section1.m에서 확인되지 않음 |

PGGB와 monthofjune URL은 `main`을 가리키는 변경 가능한 경로다. 운영 수집 시 commit SHA 또는 응답 해시로 스냅샷을 식별한다. 이 자료들을 공식 게임 데이터 배포 API로 간주하지 않는다.

## 재확인한 품질 문제

| 관측 | 위치 | 의미/대응 |
| --- | --- | --- |
| 인격 표 본문 381행, 첫 행에 `Deck`, `Ctrl K`, `로그인` | [인격 캐시](evidence/xlsm/tables/3_LimbusDeck_인격.csv) | 381개 인격이라고 세면 안 됨. 개체 스키마와 ID 조건으로 검증·격리 |
| 연심 ID 목록 464행, JSON 캐시 441행 | [연심 목록](evidence/xlsm/tables/9_연심_기프트_목록.csv), [JSON 캐시](evidence/xlsm/tables/13_쿼리1.csv) | 차이만으로 누락을 확정하지 말고 ID 집합·중복·버전을 비교 |
| JSON 미포함 검토 23행 | [대조 검토](evidence/xlsm/tables/14_YeonsimMissingGiftReview.csv) | 저장된 조사 기록이며 현재 원격 누락 목록과 동일하다고 보장하지 않음 |
| 기존 DB 보완 9행 | [보완 표](evidence/xlsm/tables/16_YeonsimGiftSupplement.csv) | 수작업 보완 근거와 현행 획득 가능성을 별도 검증 |
| 게임 한영 대조와 연신-게임명 대조 각각 40행 | [한영 대조](evidence/xlsm/tables/10_게임_한영_기프트_대조.csv) | 제한된 저장 결과. 전체 명칭 DB가 아님 |
| `[Combustion]` 같은 토큰이 설명에 있음 | JSON 캐시 `descKo` | 원문을 보존하고 버전별 키워드 매핑과 해석을 별도 저장 |
| Wiki 선택자가 테이블의 문서 내 위치에 의존 | Section1.m | 구조 변경 시 잘못된 표를 성공처럼 수집할 수 있음. 헤더·필드·표본 검증 필요 |

## 보관·수집 원칙 제안

원문, 정규화 데이터, 추천을 위한 해석은 구분해서 관리한다. 필드별 출처와 검증 상태를 유지하고, 서로 다른 출처가 충돌하면 덮어쓰지 말고 충돌 기록을 남긴다. 출처 우선순위와 재사용 가능 범위는 조사 후 정한다.

각 출처에서 수집 방법, API/파일/HTML 구조, 이용 조건·표시 의무, 갱신 신호, 대상 버전, 누락 및 삭제의 의미를 먼저 확인한다. 일시적인 빈 응답을 전체 삭제로 해석하지 않는다. 상세 갱신 흐름은 [데이터 설계](data-design.md)에 있다.
