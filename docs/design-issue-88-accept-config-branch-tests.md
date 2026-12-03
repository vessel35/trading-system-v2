# 이슈 #88 설계: `_accept_config_model`의 어댑터 비교 거부 두 분기에 시험을 더한다

- 이슈: GitHub issue #88 `[22] 시험: run_config 받아들이기 단계의 어댑터 비교 거부 분기에 시험을 더한다`
- 브랜치: `test/issue-88-accept-config-adapter-branches`
- 단계: 2(설계). 작성 2026-12-03, 같은 날 Codex 설계 검토(3단계)를 반영해 개정했다(11절). 줄 번호는 모두 HEAD `ffaa7ab` 기준이다.
- 근거: `docs/design-issue-61-mypy-pydantic.md`(이하 "#61 설계")의 사실 V23과 3.3절 N9, `.claude/OBJECTIVE.md`.
- `<S>`는 이 단계의 scratch 디렉터리
  `/private/tmp/claude-501/-Users-vincent-Projects-trading-system-v2/19b523de-8edf-4260-a671-8f395d3deb88/scratchpad`다.
  "시제품"은 `services/backtest-service/tests/test_run_config.py`를 `<S>/proto/test_run_config.py`로 복사하고 5절의 코드를 넣은
  파일이다. 저장소 작업 트리와 `.venv`는 읽기만 했고, 어떤 명령도 데이터베이스에 연결하지 않았다.

## 0. 분류

| 항목 | 판정 | 근거 |
|---|---|---|
| money-path | 아님 | 바뀌는 파일은 `services/backtest-service/tests/test_run_config.py` 하나다. 제품 코드, 주문, 체결, 사이징, 가격, 비용, Evidence는 바뀌지 않는다. |
| 제품 분기 | 변경 없음 | **No new or changed decision in product code; the product flowchart (4.3) is unchanged and is drawn only to map tests to existing branches.** |
| 시험 쪽 새 결정 | 하나 | 시험 도우미가 어느 어댑터 호출의 스키마를 고칠지 고르는 분기(`candidate not in models`)다. 4.4의 순서도로 그린다. |

## 1. 지금 잘못된 것

| # | 내용 | 근거 |
|---|---|---|
| P1 | `services/backtest-service/backtest_service/config/run_config.py`의 `_accept_config_model` 202행 `raise`(`does not point to its own schema arm`)와 206행 `raise`(`changed while adding another policy`)를 지나는 시험이 없다. 두 `raise`를 지워도 기존 시험은 모두 통과한다. | #61 설계 V23(당시 줄 번호 200·204행, PR #86이 `_money_management_adapter` 본문(지금 128~138행)을 두 줄 늘려 지금은 202·206행) |
| P2 | 두 분기는 정상적인 배치 경로의 입력으로도 닿는다. 이름 충돌 검사(188행)를 통과한 생성 모델이 206행에서 거부되는 경우와, 비ASCII 문자가 든 생성 모델 이름 때문에 202행에서 거부되는 경우를 재현했다. 따라서 P1의 빈틈은 이론상의 분기가 아니라 실제로 일어날 수 있는 거부가 검증되지 않은 상태다. 두 재현 모두 pydantic이 스키마 구성 요소에 이름을 붙이는 규칙에 기대므로, 새 시험은 이 입력을 쓰지 않고 어댑터가 돌려주는 스키마를 고친다(D1, D10). | V8, V14, V15 |

## 2. 확인한 사실

| # | 확인 내용 | 명령(요지) | 결과 |
|---|---|---|---|
| V1 | 도구 판과 기준 커밋 | `.venv/bin/python -c "import pydantic,sys,mypy.version"`, `pytest --version`, `ruff --version`, `git rev-parse --short HEAD` | Python 3.12.16, pydantic 2.14.4, mypy 2.4.1, pytest 9.2.0, ruff 0.17.5, HEAD `ffaa7ab`. |
| V2 | `_accept_config_model`의 줄 구성 | `grep -n` on `run_config.py` | 정의 181~206행. 이름 충돌 조건 188행, `raise` 189행. `before` 191행, `complete` 192행, `after` 193행, `after_mapping` 194~197행. 첫 반복문 198~202행(조건 201행, `raise` 202행). 둘째 반복문 203~206행(조건 205행, `raise` 206행). OBJECTIVE의 189·202·206행과 일치한다. |
| V3 | `_money_management_adapter`를 부르는 곳 | `grep -rn "_money_management_adapter\b"` | 정의 `run_config.py` 128행. 호출은 `run_config.py` 191·193행(`_accept_config_model` 안, 모듈 전역 이름으로 찾음), 252행(import 시 `_MONEY_MANAGEMENT_ADAPTER` 생성), `services/web-api/tests/test_policy_default_freeze.py` 95행뿐이다. 시험 안의 monkeypatch는 이미 만들어진 `_MONEY_MANAGEMENT_ADAPTER`(252행)와 `SELECTABLE_MONEY_MANAGEMENT_MODES`(283~285행)를 바꾸지 않는다. |
| V4 | `_accept_config_model`이 어댑터 결과에서 쓰는 것 | `run_config.py` 191·193행 읽기 | `.json_schema()` 한 메서드뿐이다. 그 결과는 `after["discriminator"]["mapping"]`(194~197행)과 `_referenced_schema`(147~178행)만 읽는다. |
| V5 | pydantic 2.14.4가 만드는 스키마 모양 | `<S>/probe_schema.py`: `_money_management_adapter((Manual, Turtle, _AdapterProbeConfig)).json_schema()` | 최상위 키 `$defs`, `discriminator`, `oneOf`. `discriminator`는 `{"mapping": {"adapter-probe": "#/$defs/_AdapterProbeConfig", "manual": "#/$defs/ManualMoneyManagementConfig", "turtle": "#/$defs/TurtleMoneyManagementConfig"}, "propertyName": "mode"}`. `$defs` 키는 세 클래스의 `__name__` 그대로이고 앞 밑줄도 유지된다. `$defs["ManualMoneyManagementConfig"]["properties"]["leverage"]`는 `{"default": 1, "maximum": 100, "minimum": 1, "title": "Leverage", "type": "integer"}`. |
| V6 | 시험용 후보 arm이 이름 충돌 검사를 통과하는가 | 같은 스크립트에서 `_schema_names`, `_referenced_schema`, `_accept_config_model` 호출 | `_schema_names`: Manual `{ManualMoneyManagementConfig}`, Turtle `{TurtleMoneyManagementConfig}`, `_AdapterProbeConfig` `{_AdapterProbeConfig}`로 겹치지 않는다. 수정 없는 `_accept_config_model(_AdapterProbeConfig, (Manual, Turtle))`은 `None`을 돌려준다. `_referenced_schema(before, m) == _referenced_schema(after, m)`이 `manual`, `turtle` 모두 참이다. |
| V7 | import 시 배치된 arm | `run_config._MONEY_MANAGEMENT_MODELS` | `ManualMoneyManagementConfig`, `TurtleMoneyManagementConfig`, `SignalExitAtrMoneyManagementConfig`. 배치된 plugin에 따라 늘거나 줄므로 새 시험은 `accepted`를 기본 두 arm으로 직접 준다. |
| V8 | monkeypatch 없이 두 분기에 닿는 입력이 있는가 | `<S>/probe_natural.py`, `<S>/probe_natural_reach.py` | 있다. 두 분기 모두 배치 경로의 입력으로 닿는다. (a) `mode: Literal["manual"] = "manual"`인 다른 이름의 후보: 193행 어댑터 생성에서 pydantic `TypeError: Value 'manual' for discriminator 'mode' mapped to multiple choices`가 나고 두 분기 모두에 닿지 않는다. (b) `mode: Literal["probe-a"] = "probe-b"`인 손 작성 후보: 202행 `ValueError: money-management mode 'probe-b' does not point to its own schema arm`. `_config_model_for`(65~125행)는 항상 `(Literal[mode], mode)`로 만들므로 (b)는 배치 경로에서 생기지 않는다. (c) 206행에는 V14의 생성 모델 둘로 닿는다. (d) 202행에는 V15의 비ASCII 이름 생성 모델로 닿는다. 개정 전 이 행은 "둘째 분기에 닿는 자연 입력은 찾지 못했다"고 적었고, (c)와 (d)를 찾지 못한 것은 이 설계의 조사 누락이었다. |
| V9 | 기존 시험 파일 | `wc -l`, `grep -n`, 기준 실행 | 505행. `import backtest_service.config.run_config as run_config_module`(14행)이 이미 있고, 이 파일에는 `monkeypatch` 사용이 없다. 같은 서비스의 `tests/test_declared_money_management.py` 107행 등이 `monkeypatch.setattr(<module>, "<name>", <value>)` 형태를 쓴다. `.venv/bin/python -m pytest services/backtest-service/tests/test_run_config.py -q`는 `29 passed`. |
| V10 | 시제품의 검사 결과 | `<S>/proto/test_run_config.py`에 대해 서비스 `pyproject.toml` 설정으로 ruff format, ruff check, mypy, pytest | `ruff format --check`: `1 file already formatted`. `ruff check`: `All checks passed!`. `services/backtest-service`에서 `../../.venv/bin/mypy --config-file pyproject.toml <시제품>`: `Success: no issues found in 1 source file`. pytest `-k "not checked_union"`: `29 passed, 3 deselected`(기존 26건과 새 3건). 제외한 3건은 `_check_with_mypy`가 `Path(__file__).resolve().parents[1]`로 서비스 디렉터리를 찾기 때문에 scratch 위치에서만 실패하는 기존 시험이고, 새 시험과 무관하다. |
| V11 | 새 시험의 검출력 | `<S>/mutate.py`: `_accept_config_model` 소스를 한 곳씩 바꿔 모듈 전역 안에서 다시 컴파일하고 새 시험 셋을 실행 | 8절 표의 M1~M4 결과 열과 같다. 바꾸지 않은 경우 셋 모두 통과. |
| V12 | 저장소 기준선 | `services/backtest-service`에서 `../../.venv/bin/mypy`, 루트에서 `ruff check services`, `ruff format --check services` | `Success: no issues found in 43 source files`, `All checks passed!`, `354 files already formatted`. |
| V13 | 시제품과 HEAD 파일의 차이 | `git diff --no-index --stat` | `1 file changed, 103 insertions(+), 4 deletions(-)`. 개정에서 도우미 docstring을 바꾼 뒤에도 줄 수가 같아 이 값 그대로다. 개정한 시제품에 V10의 ruff format, ruff check, mypy, pytest와 V11의 M1~M4를 다시 돌려 같은 결과를 얻었다. |
| V14 | 206행에 닿는 자연 입력(Codex 재현 1) | 저장소 루트에서 `.venv/bin/python <S>/probe_natural_reach.py`. 스크립트는 `test_run_config.py` 420~436행의 `_named_policy`와 같은 본문으로 policy를 만든다. alpha는 `SharedSettings`라는 dataclass 하나(`value: str = "one"`)를 설정으로 갖고, beta는 이름이 똑같이 `SharedSettings`인 서로 다른 dataclass 둘(`value: int = 2`, `value: float = 3.0`)의 tuple을 설정으로 갖는다. 둘 다 `run_config._config_model_for`로 모델을 만든다. | 재현된다. 출력: `alpha names ['AlphaPolicyConfig', 'SharedSettings']`, `beta names ['BetaPolicyConfig', '__main____SharedSettings__1', '__main____SharedSettings__2']`, `overlap []`(pydantic이 beta 단독 스키마에서 같은 이름 둘을 모듈 이름으로 한정하므로 188행이 거짓). `before alpha reachable ['AlphaPolicyConfig', 'SharedSettings']`, `after alpha reachable ['AlphaPolicyConfig', '__main____SharedSettings__1']`(합친 union에서 alpha의 중첩 정의 이름이 바뀜). after mapping은 네 mode 모두 자기 `#/$defs/<__name__>`를 가리켜 201행은 거짓. `alpha admitted None`, `beta refused: money-management mode 'alpha' changed while adding another policy`, `_deployed_money_management_models({"alpha": alpha, "beta": beta})`의 결과 `deployed modes ['alpha']`. 한정 이름의 앞부분 `__main__`은 dataclass를 정의한 모듈 이름이라, pytest 안에서 만들면 다른 이름이 된다. |
| V15 | 202행에 닿는 자연 입력(Codex 재현 2) | 같은 스크립트. `_named_policy("normal-tag", "PolicyÉ")`로 policy를 만들고 `_config_model_for`에 넣는다. | 재현된다. 출력: `model PolicyÉConfig mode default normal-tag`, `names ['PolicyÉConfig']`, `mapping target #/$defs/Policy_Config`, `expected #/$defs/PolicyÉConfig`, `refused: money-management mode 'normal-tag' does not point to its own schema arm`, `deployed modes []`. `Literal`과 기본값은 일치하지만, pydantic이 `$defs` 이름의 비ASCII 문자를 `_`로 바꾸므로 200행의 기대값과 어긋난다. |
| V16 | 새 시험과 기존 이름 충돌 시험이 고정하지 않는 하위 경우 | 저장소 루트에서 `.venv/bin/python <S>/mutate_subcases.py <S>/proto/test_run_config.py`. `_accept_config_model` 소스를 한 곳씩 바꿔 모듈 전역에서 다시 컴파일하고, 새 시험 셋과 `test_a_generated_arm_name_collision_skips_only_the_later_policy`, `test_a_nested_schema_name_collision_skips_only_the_later_policy`를 돌린다. | 바꾼 것은 K1(189행 `raise`를 `pass`로), K2(198행 `for model in complete:`를 `for model in (candidate,):`로, 이미 받아들인 arm의 mapping을 보지 않음), K3(203행 `for model in accepted:`를 `for model in accepted[:1]:`로, 나중 accepted arm의 스키마를 비교하지 않음), K4(201행을 `if mode in after_mapping and after_mapping[mode] != expected:`로, mapping 키가 없으면 통과)다. 네 경우 모두 다섯 시험이 전부 통과한다. K1에서 기존 두 시험이 통과하는 이유를 로그로 확인했다. beta는 각각 202행(`mode 'alpha' does not point to its own schema arm`)과 206행(`mode 'alpha-nested' changed while adding another policy`)에서 거부되어 결과 목록이 같다. |

## 3. 결정

| # | 결정 | 이유 | 버린 선택지 |
|---|---|---|---|
| D1 | `run_config_module._money_management_adapter`를 `monkeypatch.setattr`로 감싼다. 감싼 함수는 실제 어댑터를 그대로 부르고, 후보가 든 union일 때만 `json_schema()`의 deepcopy를 고친 대리 객체를 돌려준다. | 191·193행이 모듈 전역 이름으로 찾으므로(V3) 제품 코드를 바꾸지 않고 `after`만 바꿀 수 있다. `before`는 실제 스키마로 남는다. 자연 입력도 두 분기에 닿지만(V14, V15), 이 방식은 결정적이고 pydantic 내부의 이름 규칙과 무관하며 시험마다 한 가드가 읽는 값 하나만 바꾼다(D10). | 제품 훅·매개변수(OBJECTIVE가 금지). `TypeAdapter.json_schema` 전역 patch(`before`와 다른 모든 TypeAdapter까지 바뀜). `_referenced_schema` patch(비교 대상 함수 자체를 바꿔 둘째 분기의 실제 비교를 우회함). |
| D2 | 첫 분기에도 D1의 방식을 쓴다. | 두 분기가 한 방식과 한 대조 시험(D7)을 공유한다. 첫 분기가 막으려는 상황은 pydantic이 arm을 다른 `$defs` 이름으로 옮기는 것이고(V15가 실제 예), mapping을 고치는 편이 그 상황에 가깝다. | V8 (b)의 어긋난 기본값 후보. 첫 분기에만 닿고, `type: ignore[assignment]`나 `create_model`로 타입 검사를 피해야 하며, 배치 경로에서는 생길 수 없는 결함을 시험한다. V15의 비ASCII 이름 후보는 D10. |
| D3 | "후보가 든 union"은 `candidate not in models`로 가린다. | 191행은 `accepted`, 193행은 `(*accepted, candidate)`를 넘긴다(V2). 클래스의 `in`은 동일성 비교다. 대조 시험이 호출 순서와 인자를 단언한다. | 호출 횟수로 가리기(호출 순서가 바뀌면 조용히 틀림). |
| D4 | 후보는 시험 모듈 수준의 평범한 `BaseModel` `_AdapterProbeConfig`(`mode: Literal["adapter-probe"] = "adapter-probe"`, `extra="forbid"`)다. | 이름 충돌 검사를 통과하고(V6) `$defs` 키가 `__name__`과 같다(V5). policy dataclass와 `_config_model_for`가 필요 없다. | `_named_policy`로 만든 policy를 `_config_model_for`에 넣기(검사 대상과 무관한 부품이 늘어남). |
| D5 | `accepted`는 `(ManualMoneyManagementConfig, TurtleMoneyManagementConfig)`로 직접 준다. | 배치된 plugin 목록과 무관해진다(V7). | `_MONEY_MANAGEMENT_MODELS`. |
| D6 | 새 시험은 `_accept_config_model`을 직접 부른다. | `_deployed_money_management_models`는 228~243행에서 모든 `Exception`을 잡아 로그만 남기므로 예외 형식과 메시지를 `pytest.raises`로 볼 수 없다. | `_deployed_money_management_models`와 `caplog`. |
| D7 | 고치지 않는 대리 객체로 같은 경로를 지나는 대조 시험을 둔다. | 대리 객체만으로는 거부가 나지 않음을 보여, 두 거부 시험의 원인이 스키마 수정뿐임을 보인다. 호출 기록으로 patch가 실제로 쓰였음도 보인다. | 대조 없이 두 시험만. |
| D8 | 첫 분기의 수정은 `mapping["adapter-probe"]`를 `"#/$defs/ManualMoneyManagementConfig"`로, 둘째 분기의 수정은 `$defs["ManualMoneyManagementConfig"]["properties"]["leverage"]["default"]`를 `1`에서 `2`로 바꾼다. | 첫 수정은 존재하는 다른 arm을 가리키므로 다른 예외(`KeyError`)가 섞이지 않는다. 둘째 수정은 mapping을 건드리지 않아 첫 반복문을 세 mode 모두 통과하고, 둘째 반복문의 첫 mode `manual`에서 거부된다. | Turtle 쪽 수정. 개정 전에는 "메시지의 mode만 다르고 얻는 것이 없다"고 적었는데, 이것은 이 설계의 오류였다. Turtle 쪽 수정은 나중 accepted arm의 비교가 빠지는 결함(V16 K3)을 잡는 값이 있다. 그래도 넣지 않는 이유는 N6이다. |
| D9 | 대리 객체 `_RewrittenSchema`는 `json_schema()`만 가진다. 감싼 함수의 반환 형식은 `object`다. | `_accept_config_model`은 `.json_schema()`만 쓴다(V4). `monkeypatch.setattr`은 값의 형식을 묻지 않고, mypy strict가 통과한다(V10). | `TypeAdapter` 하위 클래스(필요 없는 결합). |
| D10 | 버린 선택지: 자연 입력. V14와 V15의 입력은 새 시험에 쓰지 않는다. | 두 입력은 pydantic이 스키마 구성 요소에 붙이는 이름 규칙(같은 이름을 모듈 이름으로 한정하는 방식, 비ASCII 문자를 `_`로 바꾸는 방식)에 기대어 분기에 닿는다. 이 규칙은 pydantic의 공개 보장이 아니고, V14의 한정 이름은 정의한 모듈 이름에 따라 달라진다. pydantic 판이 바뀌면 시험이 원인 없이 다른 분기로 가거나 거부가 사라질 수 있다. D1의 방식은 결정적이고 이 규칙과 무관하다. | V14의 두 policy로 206행 시험, V15의 `PolicyÉ` policy로 202행 시험. |

## 4. 다이어그램

범례: `<<existing>>` 그대로, `<<changed>>` 이 변경이 바꿈, `<<new>>` 이 변경이 더함, `<<external>>` 서드파티.
sequence diagram과 순서도에서는 참여자와 노드 이름 끝에 같은 표시를 괄호로 붙인다. 제품 쪽 요소는 모두 existing이다.

### 4.1 클래스 다이어그램

```mermaid
classDiagram
    direction LR
    class BaseModel {
        <<external pydantic>>
        +model_json_schema() dict
    }
    class TypeAdapter~T~ {
        <<external pydantic>>
        +json_schema() dict[str, Any]
    }
    class ManualMoneyManagementConfig {
        <<existing run_config.py 42-50>>
        +mode: Literal['manual'] = 'manual'
        +leverage: int = 1
        +reward_risk: float = 2.0
        +atr_stop_multiple: float = 2.0
    }
    class TurtleMoneyManagementConfig {
        <<existing run_config.py 53-62>>
        +mode: Literal['turtle'] = 'turtle'
        +n_period: int = 20
        +n_timeframe: Literal['1d'] = '1d'
        +stop_n_multiple: float = 2.0
        +leverage_cap: int = 10
    }
    class run_config {
        <<existing module backtest_service.config.run_config>>
        +_money_management_adapter(models: Sequence[type[BaseModel]]) TypeAdapter[Any]
        +_schema_names(model: type[BaseModel]) frozenset[str]
        +_referenced_schema(schema: Mapping[str, Any], mode: str) tuple[str, dict[str, Any]]
        +_accept_config_model(candidate: type[BaseModel], accepted: Sequence[type[BaseModel]]) None
        +_deployed_money_management_models(policies: Mapping[str, type[MoneyManagementBase]] | None = None) tuple[type[BaseModel], ...]
    }
    class _AdapterProbeConfig {
        <<new test_run_config.py>>
        +model_config = ConfigDict(extra='forbid')
        +mode: Literal['adapter-probe'] = 'adapter-probe'
    }
    class _RewrittenSchema {
        <<new test_run_config.py>>
        -_schema: dict[str, Any]
        +__init__(schema: dict[str, Any]) None
        +json_schema() dict[str, Any]
    }
    class test_run_config {
        <<changed module tests/test_run_config.py>>
        +_BUILT_IN_ARMS: tuple[type[BaseModel], ...]  new
        +_rewrite_schema_after_adding(monkeypatch, candidate, rewrite) list[tuple[type[BaseModel], ...]]  new
        +test_an_unedited_schema_lets_a_distinct_arm_join(monkeypatch) None  new
        +test_a_mode_mapped_to_another_arm_is_refused(monkeypatch) None  new
        +test_an_accepted_arm_whose_schema_moves_is_refused(monkeypatch) None  new
    }
    BaseModel <|-- ManualMoneyManagementConfig
    BaseModel <|-- TurtleMoneyManagementConfig
    BaseModel <|-- _AdapterProbeConfig
    run_config ..> TypeAdapter : builds
    _RewrittenSchema ..> TypeAdapter : stands in for json_schema only
    test_run_config ..> run_config : monkeypatch.setattr _money_management_adapter
    test_run_config ..> _AdapterProbeConfig : candidate
    test_run_config ..> _RewrittenSchema : returned for the complete union
```

### 4.2 sequence diagram

**경로 S0: 이름 충돌(existing, 바뀌지 않음).** 기존 시험이 `_deployed_money_management_models`를 거쳐 지난다.

```mermaid
sequenceDiagram
    participant T as test_a_generated_arm_name_collision_skips_only_the_later_policy (existing)
    participant D as run_config._deployed_money_management_models (existing)
    participant A as run_config._accept_config_model (existing)
    participant N as run_config._schema_names (existing)
    T->>D: policies alpha and beta, both classes named SamePolicy
    D->>A: candidate alpha config, accepted Manual and Turtle (lines 230-233)
    loop once per accepted arm, then once for the candidate (lines 186-187)
        A->>N: _schema_names(model)
        N-->>A: frozenset of that one model's component names
    end
    A->>A: overlap of accepted names and candidate names is empty (line 188 false)
    Note over A: lines 191-206 run on the real adapter and refuse nothing
    A-->>D: None
    D->>D: generated.append(alpha config) after admission returns (line 234)
    D->>A: candidate beta config, accepted Manual, Turtle and alpha
    loop once per accepted arm, then once for the candidate (lines 186-187)
        A->>N: _schema_names(model)
        N-->>A: frozenset of that one model's component names
    end
    A->>A: overlap contains SamePolicyConfig (line 188 true)
    A-->>D: raise ValueError money-management schema component names collide (line 189)
    D->>D: except (Exception, SystemExit), _LOGGER.exception, beta not appended (lines 235-243)
    D-->>T: models with mode alpha only
```

**경로 S1~S3: 새 시험 셋.** `_rewrite_schema_after_adding`이 191·193행의 호출을 가로챈다.

```mermaid
sequenceDiagram
    participant T as new test (new)
    participant H as _rewrite_schema_after_adding (new)
    participant MP as pytest.MonkeyPatch (external)
    participant A as run_config._accept_config_model (existing)
    participant N as run_config._schema_names (existing)
    participant W as adapter wrapper inside H (new)
    participant R as real _money_management_adapter (existing)
    participant RS as _RewrittenSchema (new)
    participant RF as run_config._referenced_schema (existing)

    T->>H: monkeypatch, _AdapterProbeConfig, rewrite
    H->>MP: setattr(run_config_module, "_money_management_adapter", W)
    H-->>T: requested list, empty
    T->>A: _AdapterProbeConfig, _BUILT_IN_ARMS
    loop Manual, Turtle, then _AdapterProbeConfig (lines 186-187)
        A->>N: _schema_names(model)
        N-->>A: frozenset of that one model's component names
    end
    A->>A: overlap is empty (line 188 false)
    A->>W: accepted only (line 191)
    W->>R: accepted only
    R-->>W: TypeAdapter
    W-->>A: real TypeAdapter, candidate not in models
    A->>A: before = real json_schema()
    A->>W: accepted plus candidate (line 193)
    W->>R: accepted plus candidate
    R-->>W: TypeAdapter
    W->>W: deepcopy of json_schema(), then rewrite(schema)
    W-->>A: RS holding the edited schema
    A->>RS: json_schema()
    RS-->>A: after = edited schema
    alt S1 control, rewrite does nothing
        A->>A: every mapping entry names its own arm (line 201 false three times)
        loop mode manual, then turtle (lines 203-205)
            A->>RF: _referenced_schema(before, mode)
            RF-->>A: (target, reachable)
            A->>RF: _referenced_schema(after, mode)
            RF-->>A: (target, reachable)
            A->>A: the two tuples are equal (line 205 false)
        end
        A-->>T: None
        T->>T: assert requested equals accepted then accepted plus candidate
    else S2 mapping for adapter-probe points to ManualMoneyManagementConfig
        A->>A: manual and turtle match, adapter-probe does not (line 201 true)
        A-->>T: raise ValueError money-management mode 'adapter-probe' does not point to its own schema arm (line 202)
    else S3 Manual leverage default changed from 1 to 2 in after
        A->>A: every mapping entry names its own arm (line 201 false three times)
        A->>RF: _referenced_schema(before, "manual")
        RF-->>A: (target, reachable) with leverage default 1
        A->>RF: _referenced_schema(after, "manual")
        RF-->>A: (target, reachable) with leverage default 2
        A->>A: the two tuples differ (line 205 true)
        A-->>T: raise ValueError money-management mode 'manual' changed while adding another policy (line 206)
    end
    MP->>MP: undo at test teardown restores the real adapter
```

### 4.3 순서도: `_accept_config_model`(제품, 바뀌지 않음)

```mermaid
flowchart TD
    S(["_accept_config_model(candidate, accepted) (existing, line 181)"])
    C{"collisions between accepted names and candidate names non-empty? (existing, line 188)"}
    R0["raise ValueError: money-management schema component names collide (existing, line 189)"]
    B["before = adapter(accepted).json_schema(), after = adapter(accepted plus candidate).json_schema() (existing, lines 191-193)"]
    L1{"for each model in accepted plus candidate: mapping entry of its mode differs from its own $defs name? (existing, line 201)"}
    R1["raise ValueError: mode does not point to its own schema arm (existing, line 202)"]
    L2{"for each model in accepted: referenced schema of its mode differs between before and after? (existing, line 205)"}
    R2["raise ValueError: mode changed while adding another policy (existing, line 206)"]
    OK(["return None (existing)"])
    S --> C
    C -- "yes (F1)" --> R0
    C -- "no" --> B --> L1
    L1 -- "yes for some model (F3)" --> R1
    L1 -- "no for all" --> L2
    L2 -- "yes for some model (F4)" --> R2
    L2 -- "no for all (F2)" --> OK
```

### 4.4 순서도: 시험 도우미의 어댑터 감싸기(new)

```mermaid
flowchart TD
    W(["adapter(models) inside _rewrite_schema_after_adding (new)"])
    A["append tuple(models) to requested, built = real adapter(models) (new)"]
    Q{"candidate not in models? (new)"}
    P["return built, the real TypeAdapter (new, H1)"]
    E["schema = deepcopy(built.json_schema()), rewrite(schema) (new)"]
    X["return _RewrittenSchema(schema) (new, H2)"]
    W --> A --> Q
    Q -- "yes, the before call" --> P
    Q -- "no, the after call" --> E --> X
```

## 5. pseudo code

시제품에서 ruff, mypy, pytest를 통과한 코드 그대로다(V10). 구현은 이 코드를 6절의 위치에 넣는다.

```python
class _AdapterProbeConfig(BaseModel):
    """An arm whose schema component names collide with nothing the built-in arms use."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["adapter-probe"] = "adapter-probe"


_BUILT_IN_ARMS: tuple[type[BaseModel], ...] = (
    ManualMoneyManagementConfig,
    TurtleMoneyManagementConfig,
)


class _RewrittenSchema:
    """Stand in for the complete union's adapter and serve an edited copy of its schema."""

    def __init__(self, schema: dict[str, Any]) -> None:
        self._schema = schema

    def json_schema(self) -> dict[str, Any]:
        return self._schema


def _rewrite_schema_after_adding(
    monkeypatch: pytest.MonkeyPatch,
    candidate: type[BaseModel],
    rewrite: Callable[[dict[str, Any]], None],
) -> list[tuple[type[BaseModel], ...]]:
    """Edit only the schema of the union that already holds ``candidate``.

    Ordinary deployed policies can reach both refusals too, but only through how pydantic
    names schema components. Editing what the adapter returns isolates each guard instead,
    one edit per refusal, without relying on those naming rules. The union without the
    candidate keeps its real schema as the baseline. The returned list records each union.
    """
    real_adapter = run_config_module._money_management_adapter
    requested: list[tuple[type[BaseModel], ...]] = []

    def adapter(models: Sequence[type[BaseModel]]) -> object:
        requested.append(tuple(models))
        built = real_adapter(models)
        if candidate not in models:
            return built
        schema = copy.deepcopy(built.json_schema())
        rewrite(schema)
        return _RewrittenSchema(schema)

    monkeypatch.setattr(run_config_module, "_money_management_adapter", adapter)
    return requested


def test_an_unedited_schema_lets_a_distinct_arm_join(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stand-in alone refuses nothing, so an edit is the only cause of each refusal."""
    requested = _rewrite_schema_after_adding(monkeypatch, _AdapterProbeConfig, lambda schema: None)

    _accept_config_model(_AdapterProbeConfig, _BUILT_IN_ARMS)

    assert requested == [_BUILT_IN_ARMS, (*_BUILT_IN_ARMS, _AdapterProbeConfig)]


def test_a_mode_mapped_to_another_arm_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every mode must still name its own component once the candidate has joined."""

    def point_the_probe_at_manual(schema: dict[str, Any]) -> None:
        mapping = schema["discriminator"]["mapping"]
        mapping["adapter-probe"] = "#/$defs/ManualMoneyManagementConfig"

    _rewrite_schema_after_adding(monkeypatch, _AdapterProbeConfig, point_the_probe_at_manual)

    with pytest.raises(
        ValueError,
        match="money-management mode 'adapter-probe' does not point to its own schema arm",
    ):
        _accept_config_model(_AdapterProbeConfig, _BUILT_IN_ARMS)


def test_an_accepted_arm_whose_schema_moves_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    """Adding a policy must leave every accepted arm's schema exactly as it was."""

    def move_the_manual_leverage_default(schema: dict[str, Any]) -> None:
        manual = schema["$defs"]["ManualMoneyManagementConfig"]
        manual["properties"]["leverage"]["default"] = 2

    _rewrite_schema_after_adding(monkeypatch, _AdapterProbeConfig, move_the_manual_leverage_default)

    with pytest.raises(
        ValueError,
        match="money-management mode 'manual' changed while adding another policy",
    ):
        _accept_config_model(_AdapterProbeConfig, _BUILT_IN_ARMS)
```

두 `match` 문자열에는 정규식 특수 문자가 없다(`'`와 `-`는 문자 그대로 맞는다).

## 6. 바뀌는 것

파일은 `services/backtest-service/tests/test_run_config.py` 하나다. 줄 번호는 HEAD `ffaa7ab`의 그 파일 기준이다.

| # | 줄 | 전 | 후 |
|---|---|---|---|
| C1 | 3(앞에 새 줄) | `import inspect` | 그 앞에 `import copy` |
| C2 | 7 | `from collections.abc import Mapping` | `from collections.abc import Callable, Mapping, Sequence` |
| C3 | 12 | `from typing import Any, ClassVar, cast` | `from typing import Any, ClassVar, Literal, cast` |
| C4 | 16 | `from backtest_service.config import RunConfig` | 여러 줄 import: `ManualMoneyManagementConfig`, `RunConfig`, `TurtleMoneyManagementConfig` |
| C5 | 17~21 | `SELECTABLE_MONEY_MANAGEMENT_MODES`, `_deployed_money_management_models`, `validate_money_management_config` | 둘째 줄로 `_accept_config_model` 추가 |
| C6 | 31 | `from pydantic import ValidationError` | `from pydantic import BaseModel, ConfigDict, ValidationError` |
| C7 | 470과 473 사이 | `test_a_nested_schema_name_collision_skips_only_the_later_policy`의 끝(470행) 다음 빈 줄 둘, 이어 `test_an_annotation_that_ends_the_process_is_caught_like_any_other_fault`(473행) | 5절의 코드 블록 전체(빈 줄 둘로 앞뒤를 나눔) |

차이는 `1 file changed, 103 insertions(+), 4 deletions(-)`다(V13). import 순서는 `ruff check`의 isort 규칙(`I`)을 통과했다(V10).

## 7. 하지 않는 것

| # | 하지 않는 것 | 이유 |
|---|---|---|
| N1 | `run_config.py`를 비롯한 제품 코드 수정, 훅이나 매개변수 추가 | OBJECTIVE 범위 밖. |
| N2 | 이름 충돌 경로(F1) 시험의 메시지 단언 추가 | 기존 시험 둘이 지나지만(#61 설계 V23, 4.2 S0), 남은 mode 목록만 단언하므로 189행 `raise`를 지워도 통과한다(V16 K1). 이 빈틈은 실재하지만 이슈 #88의 대상(202·206행)이 아니다. |
| N3 | `_referenced_schema`의 `non-local schema reference` 거부(159행)와 193행 어댑터 생성의 pydantic `TypeError`(V8 (a)) 시험 | `_accept_config_model`의 두 분기와 별개의 경로이고 이슈 #88의 범위가 아니다. |
| N4 | V8 (b)의 어긋난 기본값 후보로 첫 분기를 따로 시험 | D2. |
| N5 | 다른 시험 파일, 의존성, 데이터베이스 | OBJECTIVE 범위 밖. 새 시험은 데이터베이스에 연결하지 않는다. |
| N6 | 두 분기 안의 하위 경우(mapping 키가 없음, 이미 받아들인 arm의 mapping이 틀림, 나중 accepted arm의 스키마가 바뀜) 시험 | 이슈 #88은 두 `raise`마다 그것을 지나는 시험 하나를 요구한다. 하위 경우를 모두 고정하는 것은 의도적으로 목표에서 뺐다. 빠진 경우와 그것을 보인 파괴는 8.3에 적는다. |

## 8. 시험 계획

### 8.1 경로와 분기별 시험

| 경로·분기 | 시험 | 상태 | 기대 결과 |
|---|---|---|---|
| S0, F1: 이름이 겹침(188행 참, 189행 `raise`) | `test_a_generated_arm_name_collision_skips_only_the_later_policy`, `test_a_nested_schema_name_collision_skips_only_the_later_policy` | existing | HEAD에서 두 시험 모두 189행을 지난다. 단언은 남은 mode 목록 `["alpha"]`, `["alpha-nested"]`뿐이고, 예외 형식, 메시지, 어느 `raise`가 거부했는지는 단언하지 않는다. 189행 `raise`를 지워도 beta가 202행과 206행에서 대신 거부되어 둘 다 통과한다(V16 K1). 즉 이 행은 F1을 지나는 시험이 있다는 뜻이지 F1의 `raise`를 고정한다는 뜻이 아니다(N2). |
| S1, F2: 겹침 없음, mapping 일치, 참조 스키마 같음(`None` 반환) | `test_an_unedited_schema_lets_a_distinct_arm_join` | new | 예외 없음. `requested == [_BUILT_IN_ARMS, (*_BUILT_IN_ARMS, _AdapterProbeConfig)]`. 호출 기록을 단언하는 시험은 이것 하나다. |
| F2(대리 객체 없이) | `test_a_factory_default_stays_optional_in_the_generated_model`, `test_a_policy_with_no_expressible_schema_is_skipped_not_raised` | existing | 생성된 `factory-default` arm이 받아들여진다. |
| S2, F3: 201행 참, 202행 `raise` | `test_a_mode_mapped_to_another_arm_is_refused` | new | `ValueError`, 메시지 `money-management mode 'adapter-probe' does not point to its own schema arm`. 고정하는 하위 경우는 하나다. 후보의 mapping 항목이 존재하는 다른 arm을 가리키는 경우다. 나머지는 8.3. |
| S3, F4: 201행 세 번 거짓, 205행 참, 206행 `raise` | `test_an_accepted_arm_whose_schema_moves_is_refused` | new | `ValueError`, 메시지 `money-management mode 'manual' changed while adding another policy`. 고정하는 하위 경우는 하나다. 첫 accepted arm `manual`의 참조 스키마가 바뀌는 경우다. 나머지는 8.3. |
| H1: 도우미의 before 호출(`candidate not in models` 참) | `test_an_unedited_schema_lets_a_distinct_arm_join` | new | `requested[0] == _BUILT_IN_ARMS`를 단언한다. S3는 H1을 따로 단언하지 않는다. S3의 거부가 나려면 `before`가 고쳐지지 않아야 하므로 간접 근거일 뿐이다. |
| H2: 도우미의 after 호출(거짓) | `test_an_unedited_schema_lets_a_distinct_arm_join`(직접), S2와 S3 시험(간접) | new | S1만 `requested[1] == (*_BUILT_IN_ARMS, _AdapterProbeConfig)`를 단언한다. S2와 S3는 호출 기록을 단언하지 않고, 그 수정으로만 날 수 있는 거부 메시지로 H2가 쓰였음을 간접으로 보인다. |

### 8.2 인수 시험(7단계)용 파괴와 시제품에서 관찰한 결과(V11)

| # | 파괴 | 대조(S1) | S2 시험 | S3 시험 |
|---|---|---|---|---|
| M1 | 202행 `raise`를 `pass`로 | 통과 | **실패** `DID NOT RAISE ValueError` | 통과 |
| M2 | 201행 `!=`를 `==`로 | **실패** `ValueError ... mode 'manual' does not point ...` | **실패** `Regex pattern did not match` | **실패** `Regex pattern did not match` |
| M3 | 206행 `raise`를 `pass`로 | 통과 | 통과 | **실패** `DID NOT RAISE ValueError` |
| M4 | 205행 `!=`를 `==`로 | **실패** `ValueError ... mode 'manual' changed ...` | 통과 | **실패** `Regex pattern did not match`(mode `turtle`에서 거부) |

M1과 M3는 #61 설계 V23에 따라 기존 시험으로는 잡히지 않는다.

### 8.3 시험하지 않는 하위 경우(의도한 비목표, N6)

이슈 #88은 `raise`마다 시험 하나를 요구하므로, 아래 하위 경우는 일부러 시험하지 않는다. 각 경우를 놓치는 파괴를 넣어도 새 시험 셋과 기존 이름 충돌 시험 둘이 모두 통과함을 확인했다(V16). 7단계의 인수 시험은 이 파괴들을 "잡혀야 할 파괴"로 다루지 않는다.

| # | 다루지 않는 하위 경우 | 그것을 놓치는 파괴 | 결과(V16) |
|---|---|---|---|
| K1 | 이름 충돌 `raise`(189행) 자체 | 189행 `raise`를 `pass`로 | 다섯 시험 모두 통과. 기존 두 시험은 202·206행에서 대신 거부된다. 이 이슈의 대상이 아니다(N2). |
| K2 | 이미 받아들인 arm의 mapping이 틀림 | 198행 반복을 후보 하나로 줄임 | 다섯 시험 모두 통과. S2는 후보의 mapping만 고친다. |
| K3 | 나중 accepted arm(turtle)의 스키마가 바뀜 | 203행 반복을 `accepted[:1]`로 줄임 | 다섯 시험 모두 통과. S3는 첫 arm `manual`만 고친다. |
| K4 | mapping에 어떤 mode의 키가 없음 | 201행을 "키가 있고 값이 다를 때만"으로 바꿈 | 다섯 시험 모두 통과. S2는 키를 지우지 않고 값을 바꾼다. |

## 9. 검증 명령과 기대 출력

| # | 명령(저장소 루트, 따로 적은 경우 제외) | 기대 출력 |
|---|---|---|
| Q1 | `.venv/bin/python -m pytest services/backtest-service/tests/test_run_config.py -q` | `32 passed`, exit 0(기준선 `29 passed`보다 3건 많음). |
| Q2 | `.venv/bin/python -m pytest services/backtest-service/tests/test_run_config.py -q -k "unedited_schema or mapped_to_another_arm or schema_moves"` | `3 passed, 29 deselected`, exit 0. |
| Q3 | `cd services/backtest-service && ../../.venv/bin/mypy` | `Success: no issues found in 43 source files`, exit 0(새 파일이 없어 수는 그대로). |
| Q4 | `.venv/bin/ruff check services` | `All checks passed!`, exit 0. |
| Q5 | `.venv/bin/ruff format --check services` | `354 files already formatted`, exit 0. |
| Q6 | `.venv/bin/python -m pytest services -q`(개발 DB 127.0.0.1:55432 켠 상태) | exit 0, passed가 이 변경 전 같은 명령보다 3건 많다. 이 수는 5단계에서 실제 실행으로 확인한다. |
| Q7 | `git diff --stat HEAD -- services/backtest-service/backtest_service` | 출력 없음(제품 코드 불변). |
| Q8 | `git diff --stat HEAD -- services/backtest-service/tests/test_run_config.py` | `1 file changed, 103 insertions(+), 4 deletions(-)`. |

## 10. 닫는 조건

- 202행과 206행의 `raise`를 각각 지나는 새 시험이 있고, 각 시험이 `ValueError`와 8.1의 메시지를 단언한다.
- 대조 시험이 같은 대리 경로에서 예외 없이 끝나고 두 호출의 인자를 단언한다.
- 9절의 Q1~Q8이 기대대로이고, 7단계에서 M1~M4가 8.2의 대로 잡히며 모두 되돌려진다. 8.3의 K1~K4는 잡히지 않는 것이 예상된 결과다.
- 제품 코드의 차이가 없다(Q7).

## 11. Codex 설계 검토 결과와 처리

검토는 `codex exec --sandbox read-only`로 `gpt-6.2-sol`, reasoning effort high에서 받았고, 원문은 `<S>/codex-design.txt` 끝의 Findings 절이다. Codex는 Blocking 하나와 Non-blocking 둘을 냈다. Codex는 또한 새 시험 셋이 통과하고 8.2의 M1~M4가 모두 잡힌다고 확인했다.

| # | 분류 | 지적 | 받아들임 | 처리 |
|---|---|---|---|---|
| 1 | Blocking | P2, V8, 도우미 docstring이 정상 입력으로는 두 거부에 닿을 수 없다고 잘못 적었다. Codex는 206행을 이름이 같은 중첩 dataclass를 쓰는 두 생성 policy로, 202행을 비ASCII 이름의 생성 모델 `PolicyÉConfig`로 재현했다. | 받아들임 | 이것은 이 설계의 사실 오류였다. 개정 전 P2는 "이름 충돌 검사를 통과한 입력은 두 분기에 닿지 않는다"고 했고, V8은 "둘째 분기에 닿는 자연 입력은 찾지 못했다"고 했으며, docstring은 "이름 충돌 검사가 기존 arm을 옮길 수 있는 모든 정상 입력을 거른다"고 했다. 두 재현을 `.venv/bin/python <S>/probe_natural_reach.py`로 직접 돌려 둘 다 재현됨을 확인했고, 정확한 명령과 출력을 V14와 V15로 적었다. P2는 두 분기가 배치 경로의 입력으로 닿는다는 사실과 그래서 빈틈이 실제 위험이라는 점으로 고쳤다. V8은 (c)와 (d)를 더하고 개정 전 결론이 조사 누락이었다고 적었다. 도우미 docstring은 정상 입력도 두 거부에 닿지만 pydantic의 이름 규칙을 거쳐서만 닿으며, 어댑터 결과를 고치는 방식은 거부마다 수정 하나로 각 가드를 떼어 낸다고 고쳤다. monkeypatch 방식(D1)은 유지하고, 결정적이며 pydantic 내부 이름 규칙과 무관하다는 이유를 D1에 더했다. 자연 입력을 시험에 쓰는 선택지는 D10으로 버린 이유와 함께 적었다. 개정한 docstring을 시제품에 넣고 ruff format, ruff check, mypy, pytest, M1~M4를 다시 돌려 같은 결과를 얻었고, 차이 줄 수는 그대로다(V13). |
| 2 | Non-blocking | 다이어그램이 기존 요소의 세부를 잘못 그렸다. `_deployed_money_management_models`의 매개변수와 잡는 예외, `_schema_names`와 `_referenced_schema`의 반환값, 받아들인 뒤 append하는 주체, Turtle 클래스의 필드가 틀리거나 빠졌다. | 받아들임 | 이 설계가 그린 기존 요소의 오류였다. 클래스 다이어그램의 `_deployed_money_management_models` 시그니처를 `policies: Mapping[str, type[MoneyManagementBase]] \| None = None`으로 고쳤고, `TurtleMoneyManagementConfig`에 `n_period: int = 20`, `n_timeframe: Literal['1d'] = '1d'`, `stop_n_multiple: float = 2.0`, `leverage_cap: int = 10`을 더했다. 4.2의 두 sequence diagram에서 `_schema_names`는 모델 하나마다 불려 그 모델의 `frozenset`을 돌려주고 겹침 계산은 `_accept_config_model`이 하도록 고쳤다. `_referenced_schema`는 스키마 하나와 mode 하나마다 불려 `(target, reachable)` tuple을 돌려주고, 같음 비교는 `_accept_config_model`이 하도록 고쳤다. S0에서는 alpha를 `generated`에 더하는 것이 `_accept_config_model`이 돌아온 뒤 호출자(234행)의 일이고, 잡는 예외가 `(Exception, SystemExit)`(235행)임을 그렸다. |
| 3 | Non-blocking | 8.1이 그린 경로와 분기를 모두 시험에 연결했지만, 일부 행은 시험이 실제로 하는 것보다 강한 단언을 암시했고, F3와 F4 안의 하위 경우 셋이 시험되지 않는다. | 받아들임 | 8.1의 S0·F1 행은 기존 두 시험이 남은 mode 목록만 단언하며 189행 `raise`를 지워도 통과한다고 고쳤다(V16 K1, 직접 확인). H1과 H2 행은 호출 기록을 단언하는 시험이 S1 하나뿐이고 S2와 S3는 거부 메시지로 간접 근거만 준다고 고쳤다. S2와 S3 행에는 각각 고정하는 하위 경우 하나를 적었다. 시험하지 않는 하위 경우(mapping 키가 없음, 이미 받아들인 arm의 mapping이 틀림, 나중 accepted arm의 스키마가 바뀜)는 8.3에 표로 적고, 각 경우를 놓치는 파괴를 넣어도 모든 시험이 통과함을 `<S>/mutate_subcases.py`로 확인해 V16으로 남겼다. 이것은 이슈가 `raise`마다 시험 하나를 요구하기 때문에 의도한 비목표이며 N6으로 적었다. D8의 버린 선택지에서 Turtle 쪽 수정이 "얻는 것이 없다"고 한 것은 이 설계의 오류였고, K3를 잡는 값이 있다고 고쳤다. |
