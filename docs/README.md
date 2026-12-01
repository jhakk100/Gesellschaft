# Gesellschaft 문서 안내

기준일: 2026-11-30 (Asia/Seoul). 이 문서는 첫 개발 기준선이며, 사용 경험에 따라 기능을 계속 추가한다. 범위를 영구히 고정하거나 정보 검색 도구로 축소하지 않는다.

| 문서 | 내용 |
| --- | --- |
| [요구사항](requirements.md) | 사용자 확정 사항, 수용 기준, 추후 추가 방식 |
| [개발 계획](plan.md) | 단계별 산출물과 완료 조건, 구조 제안 |
| [데이터 출처와 증거](data-sources.md) | XLSM 재조사, 출처별 용도와 품질 한계 |
| [부족한 데이터와 규칙](data-gaps.md) | 수집·검증할 규칙 목록과 의존 기능 |
| [데이터 및 상태 설계](data-design.md) | 버전, 편성, 상태, 행동, 전이, 도구 계약 |
| [모델·학습·실행 환경](model-and-training.md) | 공식 자료 확인 결과, QLoRA/RAG, 장치 선택 |
| [분석 및 재계획 예제](examples/replanning.md) | 실제 게임과 구분한 작은 실행 가능 예제 |
| [진행 상황과 결정 기록](progress.md) | 완료·미완료, 설계 제안과 미확정 결정 |
| [현재 거던 규칙 확인](current-md-rules.md) | 공식 공지·패치에서 확인한 규칙과 남은 공백 |
| [원격 출처 확인 결과](source-verification.md) | 실제 응답·리비전·이용 조건·데이터 선택 |
| [실제 DB와 사용법](database.md) | SQLite 구축 결과, 조회·갱신 명령 |
| [자동 갱신 구분](update-capabilities.md) | 구현된 자동 처리·수동 검토·미구현 영역 |
| [웹 UI/exe 검토](distribution-decision.md) | 개발과 배포 구조 추천 |
| [웹 UI 실행·사용법](ui-guide.md) | 실제 동작하는 로컬 화면, 편성·진행·백업 |
| 초기 인계 원문 | 로컬 `handoff.txt`에 보존하며 Git 업로드에서 제외 |

## 문서의 상태 표기

- **사용자 확정**: 구현해야 할 요구사항. 세부 구현이 완성됐다는 뜻은 아니다.
- **직접 확인**: 이번 작업에서 로컬 파일 또는 연결된 공식 자료로 확인한 사실.
- **설계 제안**: 변경 가능한 구현안. 사용자 결정으로 간주하지 않는다.
- **미검증/미확정**: 출처·규칙·성능·정책 확인이나 후속 선택이 필요한 항목.
- **합성 예제**: 흐름 검증을 위해 만든 가상 데이터. 실제 게임 DB와 학습 정답에 넣지 않는다.

## 보관 구조와 재현

원본 XLSM과 `evidence/` 추출 자료는 로컬 조사 파일이므로 Git 업로드에서 제외한다. 아래 추출·문서 검증 명령과 데이터 출처 문서의 `evidence/` 링크는 해당 파일을 보관한 개발 환경을 기준으로 한다. 앱 실행 및 DB·서비스 테스트는 이 파일 없이 사용할 수 있다.

`evidence/xlsm/manifest.json`에는 원본 해시, 시트·표·연결 목록, 추출 파일 경로와 해시가 있다. `raw/`에는 XML과 실제 Power Query M 코드, `tables/`에는 저장된 값만 추출한 CSV가 있다. CSV 행 수는 실제 게임 개체 수와 다를 수 있다.

추출기와 예제는 Python 표준 라이브러리만 사용한다. 문서 검증기는 `jsonschema` 패키지가 필요하다. 원본 XLSM은 읽기만 한다. 프로젝트 루트에서 다음 명령을 실행한다.

```powershell
python scripts/inspect_workbook.py
python scripts/replanning_example.py
python scripts/verify_docs.py
```

Python 명령이 Windows 앱 실행 별칭으로 연결되면 설치된 Python 실행 파일의 절대 경로를 사용한다. 이번 작업에서는 Codex 번들 Python으로 실행했다.

`jsonschema`가 없는 환경에서는 별도 가상환경에 설치하거나, 아래처럼 임시 경로에 설치해 검증할 수 있다. 이번 검증에서는 임시 경로를 사용했으며 번들 의존성 디렉터리를 변경하지 않았다.

```powershell
$validationDeps = Join-Path $env:TEMP 'gesellschaft-docs-validation-deps'
python -m pip install --target $validationDeps jsonschema
$env:PYTHONPATH = $validationDeps
python scripts/verify_docs.py
```

실제 원격 자료를 사용한 초기 SQLite 카탈로그 DB, 조회·갱신 명령, 수동 편성·진행 기록 웹 UI가 구현됐다. `Gesellschaft 실행.cmd`로 열 수 있다. RAG 인덱스, 모델 학습, 전체 거던 규칙 엔진은 구현 전이다. 합성 예제의 성공을 실제 게임 시뮬레이션 정확도로 해석하지 않는다.
