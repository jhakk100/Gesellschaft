# 원격 데이터 출처 확인 결과

확인일: 2026-11-30. 원격 응답·저장소 리비전·원문 해시를 [수집 명세](../data/source-manifest.json)에 저장했다. 이번 수집은 8개 출처 그룹, 600개 스냅샷이며 원문 합계 약 44 MB다. 공지는 이미지, JSON은 고정 커밋 URL로 보존한다. 원본 XLSM 캐시와 현재 원격 수집을 구분한다.

## 우선순위와 실제 사용

| 출처 | 확인 결과 | 이번 DB에서의 역할 |
| --- | --- | --- |
| Project Moon Steam 공지 | 공식 뉴스 API와 공지 이미지 응답 확인 | 현재 거던 식별·규칙·패치 근거. 36개 사실을 수동 검토 후 구조화 |
| [연심 공개 저장소](https://github.com/yeon-sim/yeon-sim.github.io) | 11월 26일 갱신. 인격·E.G.O·스킬·패시브·기프트·팩 구조화 자료 및 한영 텍스트 확인 | 현재 구조 데이터의 주 수집원. 게임 유래 원문과 사이트 편집 보완을 구분 |
| [한국어 게임 텍스트 미러](https://github.com/x1bViolet/Limbus-Localization-Files/tree/Korean) | Korean 브랜치 11월 26일 갱신 확인 | 명칭·설명 대조 및 한국어 우선 표시. 미러 자체를 공식 배포 API로 부르지 않음 |
| [Wiki](https://limbuscompany.wiki.gg/wiki/Mirror_of_Sisyphe) | 직접 HTTP 요청에서는 응답 성공. 웹 검색 도구에서는 일부 403 발생 | 규칙 탐색·대조용 참고. 이번 구조화 개체 DB의 주 원천으로 쓰지 않음 |
| [LimbusDeck](https://limbusdeck.com/ko/database/identities) | 인격·소속 공개 HTML 응답 확인 | 화면/목록 대조. UI 문구 혼입 위험 때문에 HTML 행을 개체로 자동 적재하지 않음 |
| [monthofjune](https://github.com/monthofjune/limbus_data) | 마지막 push 2026-07-27, 기프트 441개. meta의 인격 184/E.G.O 110 | 과거 자료 비교만 사용. 현재 정규화 DB에 자동 병합하지 않음 |
| [PGGB](https://github.com/PGGB/limbus-company-data) | 마지막 push 2023-05-29. 기존 XLSM의 한영 대조 재료 | 과거 자료 비교만 사용 |
| 연심 웹 페이지 | 기프트 목록 HTML 정상 응답 | 저장소·표시 대조. 상세 데이터는 공개 JSON 경로 이용 |

최신 push 날짜만으로 모든 필드가 현행임을 보증하지 않는다. 현재 커밋의 과거 이름을 가진 파일에는 상속되어 사용 중인 데이터와 과거/특수 항목이 함께 있을 수 있다. 실제 획득 가능성은 개별 규칙·팩 조건으로 확인해야 한다.

## 수집한 범위

연심의 `data/`에서 일본어와 preview 디렉터리를 제외한 구조 자료·한국어·영어를 수집했다. `data_override/`의 비일본어 보완은 별도 관측으로 저장하며 원문에 자동 적용하지 않았다. 한국어 미러는 기프트·인격·E.G.O·수감자·거던 UI/팩 텍스트 52개 파일을 수집했다. 다른 미러의 전체 스토리 대사나 이미지 자산은 수집 대상이 아니다.

원시 레코드는 `raw_records`, 정규화 개체는 `entities`/`entity_versions`, 한영 텍스트는 `localized_texts`, 출처 원문은 `source_snapshots`에 연결한다. 구조 필드와 설명문이 해석됐다는 뜻은 아니며, 복잡한 조건과 스킬 성장 단계의 부분 갱신 원문을 보존한다.

## 이용 조건·갱신 제약 확인

- 연심의 [LICENSE](https://github.com/yeon-sim/yeon-sim.github.io/blob/master/LICENSE)와 [NOTICE](https://github.com/yeon-sim/yeon-sim.github.io/blob/master/NOTICE.md)는 사이트가 작성한 코드·큐레이션과 게임 유래 자료의 권리를 구분한다. 작성 자료에는 PolyForm Noncommercial이 표시되어 있고 게임 유래 자료는 그 허가 범위에 포함되지 않는다. 고지 원문도 스냅샷에 보관했다.
- PGGB, monthofjune, 한국어 미러의 GitHub 메타데이터에는 라이선스가 감지되지 않았다. 공개 접근 가능성을 재배포·학습 허가로 간주하지 않는다.
- Wiki `robots.txt`에는 `search=yes, ai-train=no, use=reference`가 표시되어 있다. 자동 학습 수집원으로 사용하지 않으며 향후 RAG 사용 가능 범위도 별도로 확인한다.
- LimbusDeck의 `robots.txt`는 공개 페이지를 허용하고 `/api/`를 금지한다. 이번 작업은 공개 HTML 확인만 수행했다. 비공개 API나 인증 영역을 우회하지 않았다.

이번 결과는 로컬 개발용 출처 조사와 DB 기반이다. 외부 배포 시 포함할 원문·게임 자산·큐레이션 및 학습 데이터의 사용 범위는 별도 결정 항목으로 남긴다. 이것 때문에 현재 가능한 DB 개발을 멈추지는 않는다.

## 발견한 품질 한계

기프트 9754는 같은 원문 파일에서 `difficulty: hard` 존재 여부가 다른 두 정의가 발견되어 충돌로 기록했다. 기프트 9247은 구조 레코드는 있으나 한국어 명칭이 연결되지 않았다. 일부 패시브는 설명만 있고 실행 정의가 없으며, 일부 참조는 대상 정의가 수집 범위에 없다.

이 항목들을 임의로 채우지 않았다. 카탈로그 조회는 계속 가능하지만 해당 조건을 사용하는 정확한 시뮬레이션에는 추가 검증이 필요하다. 최신 수량과 문제 수는 [DB 상태](db-status.json)에 기록한다.
