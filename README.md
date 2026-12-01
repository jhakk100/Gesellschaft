# Gesellschaft

림버스컴퍼니의 정보 조회·편성·거울던전 진행을 돕는 로컬 도구.

Python 3.12 이상이 필요하다. 앱 실행과 아래 테스트에는 Python 표준 라이브러리만 사용하며, Node 빌드나 별도 패키지 설치는 필요 없다.

```powershell
git clone https://github.com/jhakk100/Gesellschaft.git
cd Gesellschaft
python -m app.server
```

[웹 UI](http://127.0.0.1:8765/)를 연다. 터미널 실행은 `Ctrl+C`로 종료한다.

Windows에서는 **`Gesellschaft 실행.cmd`를 더블클릭**해 실행할 수도 있다. 이 실행기로 시작한 서비스는 `Gesellschaft 종료.cmd`로 종료한다. 실행기가 Python을 찾지 못하면 `GESELLSCHAFT_PYTHON` 환경 변수에 설치된 `python.exe` 경로를 지정한다.

Python 백엔드를 사용하는 로컬 앱이다. GitHub Pages에서 직접 실행하는 구조는 아니다.

도감 검색·보유 체크·편성 편집/저장·스킬 자유 실험·거던 수동 기록·JSON 백업을 사용할 수 있다. LLM 추천·자동 전투/경로 시뮬레이션은 아직 연결되지 않았다.

기본 LCB 수감자 인격 12종은 자동 보유 처리한다. 도감은 보유/미보유 구역으로 나누며, 편성 작성에서는 보유한 인격과 E.G.O만 선택할 수 있다. 사용자 편성과 이론 편성·뉴메타를 별도로 저장한다.

검증한 카탈로그 DB 한 버전, 공개 출처 스냅샷, UI 썸네일을 포함한다. 데이터 조사 기준은 2026-11-30이며, 현재 거울던전 규칙은 일부만 구조화했다. 출처와 해시는 `data/source-manifest.json`, 이미지 출처는 `web/assets/catalog-manifest.json`에 기록한다. 게임 및 외부 자료의 권리는 [외부 자료 고지](THIRD_PARTY_NOTICES.md)를 따른다.

보유 정보·편성·던전 기록은 실행한 PC의 `data/user/`에 저장하며 Git 업로드에서 제외한다. 다른 PC로 옮길 때는 UI의 전체 기록 백업/가져오기를 사용한다. 원본 XLSM, 그 추출 자료, 개인 인계 원문과 임시 조사 파일도 이 저장소에서 제외한다.

- [웹 UI 사용법](docs/ui-guide.md)
- [전체 문서](docs/README.md)
- [자동/수동 갱신 범위](docs/update-capabilities.md)

`python -m unittest discover -s tests -v`로 DB와 서비스 동작을 검증한다. `scripts/verify_docs.py`는 별도 `jsonschema` 설치와 로컬 원본 XLSM·추출 자료가 필요한 추가 검증 도구다.
