# 이슈 #87 인수 시험 기록: 의도적 파괴와 그것을 잡는 검사

이 문서는 이슈 #87(mypy·pydantic·fastapi 판 고정과 mypy 하한 2.2)의 7단계 인수 시험 기록이다.
설계 문서 `docs/design-issue-87-pin-dev-versions.md` 6.2절의 파괴 M1~M12를 하나씩 실제 작업 트리에 적용하고,
그 파괴를 잡아야 하는 검사를 돌려 실제로 실패하는지 확인한 뒤, 파일을 손으로 고쳐 커밋된 텍스트로 되돌렸다.
설계에 없는 파괴 두 개(X1, X2)를 더해 바뀐 줄을 다른 방향에서 공격했다.

## 1. 기준

| 항목 | 값 |
|---|---|
| 브랜치 | `chore/issue-87-pin-dev-versions` |
| 기준 커밋(HEAD) | `0a39a3c` (코드 리뷰를 마친 스냅샷) |
| 시작 시 `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄. 세션 scratch 디렉터리의 `baseline87-stage7.txt`와 같다. |
| 실행 환경 | 세션 scratch 디렉터리의 가상환경 `venv87b`(Python 3.12.16). 저장소의 `.venv`는 쓰지 않았고, 가상환경을 새로 만들지 않았다. |
| 판 | mypy 2.4.1, pydantic 2.14.4, fastapi 0.165.0, pytest 9.2.0 |
| 파괴마다 돌린 검사 | 저장소 루트에서 `venv87b/bin/python -m pytest services/core-lib/tests/test_no_reduplication.py -q`. M8만 `venv87b/bin/pip install --dry-run -r services/requirements-dev.txt`. |
| 되돌리기 방법 | 파일을 손으로 편집해 원래 텍스트로 되돌렸다. M9~M11은 만든 `services/extra-svc` 디렉터리를 그 경로 그대로 `rm -r`로 지웠다. `git checkout`과 `git reset --hard`는 쓰지 않았다. |
| 되돌린 뒤 확인 | 파괴마다 되돌린 직후 같은 시험 파일을 다시 돌려 `9 passed`를 확인했고, `git diff HEAD --stat`이 빈 출력임을 확인했다. |

pytest 출력에서 실패 위치로 나오는 줄 번호는 HEAD의 `services/core-lib/tests/test_no_reduplication.py` 기준이다.
233행은 `assert entries - editable == {"mypy==2.4.1", "pydantic==2.14.4", "fastapi==0.165.0"}`, 234행은
`assert editable == {`, 263행은 dev extra를 꺼내는 `tomllib.loads(...)["project"]["optional-dependencies"]["dev"]`,
265행은 `assert floors == {`이다.

## 2. 결과 표

두 시험의 이름이 길어서 표에서는 다음 약칭을 쓴다. 부트스트랩 시험은 `test_pip_bootstrap_resolves_workspace_projects_together`,
하한 시험은 `test_every_service_dev_extra_declares_the_mypy_floor_the_code_needs`이다.

| # | 파괴(편집) | 잡은 검사 | 관측한 출력 줄 | 되돌림 |
|---|---|---|---|---|
| M1 | `services/requirements-dev.txt`의 `mypy==2.4.1`을 `mypy==2.3.1`로 바꿨다. | 부트스트랩 시험 | `test_no_reduplication.py:233: AssertionError`, 왼쪽에만 `'mypy==2.3.1'`, 오른쪽에만 `'mypy==2.4.1'`. 마지막 줄 `1 failed, 8 passed in 0.21s`. | 예 |
| M2 | `pydantic==2.14.4`를 `pydantic==2.13.5`로 바꿨다. | 부트스트랩 시험 | `test_no_reduplication.py:233: AssertionError`, 왼쪽에만 `'pydantic==2.13.5'`. `1 failed, 8 passed in 0.21s`. | 예 |
| M3 | `fastapi==0.165.0`을 `fastapi==0.163.2`로 바꿨다. | 부트스트랩 시험 | `test_no_reduplication.py:233: AssertionError`, 왼쪽에만 `'fastapi==0.163.2'`. `1 failed, 8 passed in 0.21s`. | 예 |
| M4 | `fastapi==0.165.0` 줄을 지웠다. | 부트스트랩 시험 | `test_no_reduplication.py:233: AssertionError`, 오른쪽에만 `'fastapi==0.165.0'`. `1 failed, 8 passed in 0.21s`. | 예 |
| M5 | `fastapi==0.165.0`을 `fastapi>=0.165.0`으로 바꿨다. | 부트스트랩 시험 | `test_no_reduplication.py:233: AssertionError`, 왼쪽에만 `'fastapi>=0.165.0'`. `1 failed, 8 passed in 0.21s`. | 예 |
| M6 | `services/web-api/pyproject.toml` dev extra의 `"mypy>=2.2"`를 `"mypy>=1.14"`로 되돌렸다(P8). | 하한 시험 | `test_no_reduplication.py:265: AssertionError`, `{'web-api': ['mypy>=1.14']} != {'web-api': ['mypy>=2.2']}`. `1 failed, 8 passed in 0.21s`. | 예 |
| M6b | 같은 파괴를 `services/wallet-service/pyproject.toml`에 적용했다(P7). | 하한 시험 | `test_no_reduplication.py:265: AssertionError`, `{'wallet-service': ['mypy>=1.14']} != {'wallet-service': ['mypy>=2.2']}`. `1 failed, 8 passed in 0.21s`. | 예 |
| M7 | `services/web-api/pyproject.toml` dev extra의 `"mypy>=2.2",` 줄을 지웠다. | 하한 시험 | `test_no_reduplication.py:265: AssertionError`, `{'web-api': []} != {'web-api': ['mypy>=2.2']}`. `1 failed, 8 passed in 0.21s`. | 예 |
| M8 | `mypy==2.4.1`을 `mypy==2.1.0`으로 바꾸고 pip `--dry-run` 설치를 돌렸다. | pip 해석 | exit 1. `ERROR: Cannot install backtest-service[dev]==1.5.0 and mypy==2.1.0 because these package versions have conflicting dependencies.`, 원인 줄 `backtest-service[dev] 1.5.0 depends on mypy>=2.2; extra == "dev"`, 마지막에 `ERROR: ResolutionImpossible`. | 예 |
| M9 | `services/extra-svc/pyproject.toml`을 새로 만들었다(dev extra `["mypy>=2.2"]`). | 하한 시험 | `test_no_reduplication.py:265: AssertionError`, `Left contains 1 more item: {'extra-svc': ['mypy>=2.2']}`. `1 failed, 8 passed in 0.21s`. | 예(디렉터리 삭제) |
| M10 | `services/extra-svc/pyproject.toml`을 새로 만들었다(`dev = []`). | 하한 시험 | `test_no_reduplication.py:265: AssertionError`, `Left contains 1 more item: {'extra-svc': []}`. `1 failed, 8 passed in 0.21s`. | 예(디렉터리 삭제) |
| M11 | `services/extra-svc/pyproject.toml`을 새로 만들었다(`[project.optional-dependencies]` 없음). | 하한 시험 | `test_no_reduplication.py:263: KeyError`, `KeyError: 'optional-dependencies'`. `1 failed, 8 passed in 0.21s`. | 예(디렉터리 삭제) |
| M12 | `services/requirements-dev.txt`에서 `-e ./services/core-lib[dev]` 줄을 지웠다. | 부트스트랩 시험 | `test_no_reduplication.py:234: AssertionError`, 오른쪽에만 `'-e ./services/core-lib[dev]'`. `1 failed, 8 passed in 0.21s`. | 예 |
| X1 | (추가) `services/collector/pyproject.toml` dev extra의 `"mypy>=2.2"`를 `"mypy>=2.1"`로 낮췄다(P2, P8과 다른 서비스이고 1.14가 아닌 값). | 하한 시험 | `test_no_reduplication.py:265: AssertionError`, `{'collector': ['mypy>=2.1']} != {'collector': ['mypy>=2.2']}`. `1 failed, 8 passed in 0.21s`. | 예 |
| X2 | (추가) `services/requirements-dev.txt` 끝에 `--extra-index-url https://example.invalid/simple` 줄을 덧붙였다. | 부트스트랩 시험 | `test_no_reduplication.py:233: AssertionError`, 왼쪽에만 `'--extra-index-url https://example.invalid/simple'`. `1 failed, 8 passed in 0.21s`. | 예 |

열다섯 파괴 모두 검사가 잡았다. 통과한 파괴는 없으므로 "시험이 없다"거나 "파괴가 무효였다"고 판정할 항목도 없다.
되돌린 뒤의 재실행은 열다섯 번 모두 `9 passed`, exit 0이었다.

## 3. 파괴별 세부와 설계 기대와의 차이

**M1~M5.** 설계 6.2절의 관측 결과 열은 `1 failed`라고만 적었다. 실제 마지막 줄은 `1 failed, 8 passed`이고, 실패한
시험은 매번 부트스트랩 시험 하나였으며 실패 위치는 고정 줄 세 개의 집합을 비교하는 233행이었다. 하한 시험과 나머지 일곱
시험은 통과했으므로, 이 파괴들이 의도한 단언 하나만 건드렸다는 뜻이다.

**M6.** 설계가 적은 대로 web-api(P8)와 wallet-service(P7) 두 곳에 각각 적용했다. 두 경우 모두 실패 메시지가 바뀐 서비스의
이름을 정확히 가리켰다.

**M8.** 이 파괴는 pip 해석이 하한 충돌로 거부하는지를 보려는 것이다. 그런데 출력에 `Additionally, some packages in these
conflicts have no matching distributions available for your environment: mypy`라는 줄이 함께 나왔다. 이 줄만 보면 거부의
원인이 하한이 아니라 mypy 2.1.0 배포판이 없는 데 있을 수도 있다. 그래서 저장소 밖(scratch 디렉터리)에서 같은 가상환경으로
`pip install --dry-run "mypy==2.1.0"`을 따로 돌렸다. 결과는 exit 0, `Would install mypy-2.1.0`이었다. mypy 2.1.0은 index에서
설치할 수 있으므로, M8의 거부는 `The conflict is caused by:` 아래의 두 줄(`The user requested mypy==2.1.0`과
`backtest-service[dev] 1.5.0 depends on mypy>=2.2; extra == "dev"`)이 말하는 하한 충돌 때문이다. 앞의 추가 줄은 충돌을
푸는 과정에서 mypy 후보가 모두 걸러진 것을 pip가 덧붙여 알리는 것으로 읽힌다. 파괴는 유효하고 검사는 잡았다.

**M9~M11.** 세 경우 모두 `services/extra-svc` 디렉터리는 시험 실행 전에 없음을 확인한 뒤 만들었고, 실행 뒤 그 경로를
`rm -r`로 지웠다. 지운 뒤 `git status --porcelain --untracked-files=all`은 `?? .env.bak-m4pro` 한 줄로 돌아왔다. M11의
실패 종류는 설계가 기대한 대로 `AssertionError`가 아니라 `KeyError`였고, 위치는 비교 줄(265행)이 아니라 dev extra를 꺼내는
263행이었다.

**M12.** 설계가 기대한 위치(`test_no_reduplication.py:234`의 `assert editable == {`)와 같았다. 고정 줄 세 개의 단언(233행)은
통과했으므로, 바뀐 시험이 editable 여덟 줄의 원래 단언을 따로 지킨다는 것이 확인됐다.

**X1(추가 파괴).** 설계의 M6은 하한을 원래 값 1.14로 되돌리는 경우만 본다. X1은 P8과 다른 서비스(collector)에서, 2.2에
가까운 다른 하한(2.1)으로 낮추는 경우다. 하한 시험이 목록을 문자열로 정확히 비교하므로 `mypy>=2.1`도 거부했다. 이 시험은
"2.2 이상인지"를 해석해 판단하지 않고 정확히 `mypy>=2.2`인지를 보므로, 하한을 2.2보다 높이는 변경(예 `mypy>=2.3`)도
실패할 것이다. 이 경우는 실행하지 않았고 단언의 정의에서 따라 나오는 결론이다. 이는 설계 3.3의 단언 정의("정확히 `["mypy>=2.2"]` 하나")와 일치하며, 하한을 올리려면 시험도 함께 바꿔야 한다는
뜻이다.

**X2(추가 파괴).** 설계 3.3은 바뀐 부트스트랩 시험이 세 고정 줄 외의 줄(`--extra-index-url` 등)을 거부하므로 index 혼동
방지라는 원래 목적을 지킨다고 적었다. X2는 그 주장을 직접 확인한다. `--extra-index-url` 줄은 `-e `로 시작하지 않으므로
`entries - editable`에 들어가 233행의 비교에서 실패했다. 설계의 주장대로 잡혔다.

## 4. 끝난 뒤의 작업 트리

마지막 파괴를 되돌린 뒤 이 기록을 쓰기 전의 상태는 다음과 같았다.

| 확인 | 결과 |
|---|---|
| `git diff HEAD` | 빈 출력(0줄) |
| `git status --porcelain --untracked-files=all` | `?? .env.bak-m4pro` 한 줄(기준선과 같다) |
| `services/extra-svc` | 없음 |
| 파괴한 네 파일의 `git hash-object`와 `git rev-parse HEAD:<경로>` | `services/requirements-dev.txt`(`eafc6f1`), `services/web-api/pyproject.toml`(`6567455`), `services/wallet-service/pyproject.toml`(`a6185de`), `services/collector/pyproject.toml`(`f9544d7`) 모두 HEAD의 blob과 같다. |

이 기록을 쓴 뒤의 `git status --porcelain --untracked-files=all`은 기준선의 `?? .env.bak-m4pro`에 `?? docs/acceptance-issue-87.md`
한 줄만 더해진 것이어야 한다.

파괴마다 남긴 pytest와 pip 출력 전문은 세션 scratch 디렉터리의 `stage7/` 아래(`M1.log`~`M12.log`, `M6b.log`, `X1.log`,
`X2.log`, `M8-control.log`, 그리고 각 되돌림 뒤의 `*-revert.log`)에 있다. 이 파일들은 저장소 밖에 있으며 커밋 대상이 아니다.
