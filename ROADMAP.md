# Roadmap
This is the plan for building out pytest-indigo's mock of the Indigo API. Three plugins drive it:
- **ShellyNGMQTT** and **SmartRent** use pytest-indigo today, but neither can mock Indigo devices with it.
- **PluginUpdater** is still being planned. It manages other plugins, serves a web UI and runs on a timer, so it needs parts of Indigo the other two don't.

Progress is tracked in [🛣️ Road to 1.0 (#28)](https://github.com/AaronLionsheep/pytest-indigo/issues/28) and its sub-issues.

## Where things stand
Real, tested behaviour exists for:
- `indigo.Dict` and `indigo.List`
- the enumerations
- folders (`FolderCmds`)
- `ServerInfo`
- `PluginBase` (logging, prefs UI, debug)
- the `indigo_api_version` / `plugin_prefs` fixtures and marks

Most of the device API is declared but empty. The methods in `indigo/device/models.py`, `indigo/device/commands.py` and `indigo/base/collection.py` have docstrings and no bodies, so they return `None` with no warning. A plugin's test can pass even though the mock did nothing. Variables, triggers, schedules, action groups, control pages, actions and the protocol interfaces are missing entirely.

### How the plugins work around it today
**ShellyNGMQTT** has no device tests. It tests its pure helpers (config conversion, registry, catalog) and avoids anything that needs an `indigo.Device`. Its heaviest Indigo usage, measured with a grep of its source, is:
- `indigo.Dict`
- `getDeviceStateDictFor*Type`
- `indigo.devices`, `indigo.devices.iter` and `indigo.devices.get`
- `dev.states` and `dev.pluginProps`
- `updateStateOnServer`, `updateStatesOnServer`, `updateStateImageOnServer`
- `replacePluginPropsOnServer`, `replaceOnServer`, `setErrorStateOnServer`
- `indigo.device.create`, `changeDeviceTypeId`, `getGroupList`
- `indigo.trigger.execute`
- `indigo.server.getPlugin`, `subscribeToBroadcast`

**SmartRent** built its own fakes from `MagicMock`:
- `make_device(type_id, smartrent_id, states, **attrs)` builds a `MagicMock` with `id`, `name`, `deviceTypeId`, `pluginProps`, `states`, and any extra attributes, such as `coolSetpoint`.
- `state_updates(device)` parses `updateStatesOnServer.call_args` into `{key: state_dict}`.
- Tests assert with `assert_called_once_with` on `updateStateOnServer`, `updateStateImageOnServer` and `stateListOrDisplayStateIdChanged`.
- Actions are `MagicMock(deviceAction=...)` or `MagicMock(thermostatAction=..., actionMode=...)`.
- Lifecycle methods (`deviceStartComm`, `deviceStopComm`, `didDeviceCommPropertyChange`) are called directly with fake devices.
- A session fixture sets `stopThread` and joins the plugin's asyncio thread, which would otherwise hang pytest.

The fakes work, but they hide real bugs:

| `MagicMock` behaviour | Consequence |
|---|---|
| Any attribute name works | A typo such as `dev.updateStatesOnSever(...)` passes |
| `dev.states` never changes | Code that writes a state and then reads it back sees the old value |
| No check on state keys or values | A state missing from `Devices.xml` passes, though Indigo rejects it |
| Not an `indigo.Device`, not in `indigo.devices` | `isinstance` checks and lookups by id can't be tested |
| Every test parses `call_args` | Each plugin rewrites the same helpers |

The goal is for pytest-indigo to provide the real version, so both plugins can delete their fakes and get the stricter behaviour.

**PluginUpdater** has no code yet; its plan is in its own `docs/plans/0001-ROADMAP.md`. It could be built test-first, but its plan needs Indigo features that neither the mock nor this roadmap covered:

| PluginUpdater needs to | Indigo API involved |
|---|---|
| Find installed plugins and their versions | `getInstallFolderPath()`, `Plugins/` and `Plugins (Disabled)/` bundles and their `Info.plist`, `getPluginList()` |
| Restart a plugin after swapping its bundle, including itself | `getPlugin(id).restart()` |
| Serve a web UI with CSRF and `Origin` checks | Plugin HTTP handler actions behind `/message/<plugin id>/<action>/` |
| Check for updates on a timer | `runConcurrentThread`, `self.sleep()` |
| Pick a version from cascading menus | Dynamic `List` callbacks and `CallbackMethod`s in `Actions.xml` dialogs |
| Notify with event data on 3.7+, falling back to variables on older versions | Plugin events, trigger data, `indigo.variable.updateValue` |
| Email install results | `indigo.server.sendEmailTo` |

Network calls, subprocesses and file swaps are outside pytest-indigo's scope; ordinary tools such as `responses` and `tmp_path` cover them.

## Principles
- **Fail loudly.** Every Indigo API either does what Indigo does, warns with `@partially_implemented`, or raises with `@not_implemented`. Nothing returns `None` silently.
- **Tests come from real plugins.** Each feature arrives with a few ShellyNGMQTT or SmartRent tests ported to it, which checks that the API fits how plugins are actually tested.
- **Copy Indigo's semantics, including the inconvenient ones.** For example, a device fetched from `indigo.devices` is a copy; changes to it only persist through the `...OnServer` methods.
- **Respect API versions.** Some APIs, and some parameters of existing APIs, only exist from a certain Indigo plugin API version onward. Anything new is gated with `@min_api_version`, so a plugin that supports older servers is tested against what those servers actually offer. See [API versions](#api-versions).

## API versions
The mock reports `indigo.server.apiVersion` from the `indigo_api_version` mark, fixture or ini option, and `@min_api_version("2.4")` raises `ApiVersionException` when a whole function is newer than that. Today it is used on `ServerInfo.getPluginList`, which the 2.4 release notes confirm, and on the other members listed in `src/pytest_indigo/api_versions.toml`. As the API fills in, three gaps need closing.

### Gating parameters, not just functions
Newer API versions sometimes add a parameter to an existing function. For example, API 3.7 added `event_data` to `indigo.actionGroup.execute`, which passes data about the triggering event through to the action group's actions. A plugin running on an older server can call `execute`, but not with `event_data`.

Extend the decorator so it can gate parameters:

```python
@min_api_version("3.7", params=["event_data"])
def execute(self, elem, event_data=None): ...
```

- The function stays available on every version.
- Passing a gated parameter, by keyword or by position, on an older version raises `ApiVersionException`, with a message naming the parameter and the version that added it.
- One function can be decorated more than once, for parameters added in different versions.
- The decorator also works on properties, for attributes added to existing classes.
- The decorator sets a `__pytest_indigo_min_api__` attribute so the audit can read the versions.

### Recording which version added what
The stubs only describe the latest API and say nothing about versions. Indigo publishes this information instead:
- The [API version chart](https://www.indigodomo.com/indigo/api_version_chart) maps each plugin API version to its Indigo releases.
- Each version links to its release notes at `https://www.indigodomo.com/indigo/api_release_notes/<version>`.

Keep a version map in pytest-indigo (`api_versions.toml`), built from those release notes. Each entry cites the release notes page it came from, or says it was checked against a real server:

```toml
["ActionGroupCmds.execute.event_data"]
added = "3.7"
source = "https://www.indigodomo.com/indigo/api_release_notes/3.7"
```

Entries from the 3.x release notes, as a starting point:

| API | Indigo | Change relevant to the mock |
|---|---|---|
| 3.0 | 2022.1.0 | `indigo.kStateImageSel.None` renamed to `NoImage` (Python 3) |
| 3.1 | 2022.1.2 | `allowUserCreation` attribute on `Device` in `Devices.xml` (default true) |
| 3.2 | 2022.2.0 | `indigo.server.getReflectorStatus()` |
| 3.4 | 2023.2.0 | `startup()` can return values that shut the plugin down; packages installed from `requirements.txt` |
| 3.6 | 2024.2.0 | `dict(trigger)` and `dict(schedule)` via iterators on `indigo.Trigger` / `indigo.Schedule` (3.7's notes list this again) |
| 3.7 | 2025.1.0 | `event_data` parameter on `indigo.actionGroup.execute`; `event_data` passed to plugin action callbacks |
| 3.8 | 2025.2.0 | Python 3.13 |
| 3.9 | 2026.1.0 | Tags (`indigo.server.tags`, `create_tag`, `update_tag`, `delete_tag`, `add_tag` / `remove_tag` on element commands, `subscribeToTagChanges`); `<collection>.folders.subscribeToChanges()` |

The 1.x, 2.x and 3.x release notes were read for #58, and the results are in `src/pytest_indigo/api_versions.toml`. The `@min_api_version("2.4")` on `ServerInfo.getPluginList` is confirmed by the 2.4 notes.

The long-term fix is upstream: ask the Indigo team, who publish the stubs, to write the version into each stub docstring, for example `Added in API 3.7`, so the map can be generated from the stubs.

### Versions also change what Indigo passes *to* the plugin
Version gating isn't only about what the plugin may call. From 3.7, Indigo passes `event_data` to plugin action callbacks (`def callback(self, action, dev, callerWaitingForResult, event_data=None)`). When the mock dispatches actions (Phase 1e and plugin actions in Phase 3), it passes `event_data` only when the mocked API version is 3.7 or newer. The same applies to `startup()`'s return value from 3.4: the mock only honours the shut-down request on 3.4 and newer.

### Open question: `trigger_data` on `indigo.trigger.execute`
The documented way to pass event data is `event_data`, which API 3.7 added to action group execution and to plugin action callbacks. However, the stubs also list `indigo.trigger.execute(elem, ignoreConditions=False, trigger_data=None)`, and none of the 3.0–3.9 release notes mention `trigger_data` or `indigo.trigger.execute`. Before the mock accepts `trigger_data`, find out:
- whether it is real but undocumented (the stubs were generated from Indigo's C++ bindings), and in which API version it was added;
- or whether the stub is wrong.

PluginUpdater's plan points to the first answer. It expects its plugin event to carry event data on Indigo 2025.1 (API 3.7) and newer, and 3.7's release notes describe `event_data` in plugin action callbacks as information "about the triggering event". So `trigger_data` is probably a 3.7 feature the release notes don't name, delivered to the trigger's actions as `event_data`. This needs confirming on a real server.

Until then, `trigger_data` on `indigo.trigger.execute` is `@partially_implemented`: it is accepted and recorded, with a warning that its version is unconfirmed.

### Testing across versions
- The audit (Phase 0) reports, for every member and parameter, the version that added it and whether the mock enforces it. `--check` fails when the version map lists a member or parameter as version-gated but the mock doesn't enforce it.
- `--usage` reports the lowest API version a plugin's code needs. If that's higher than the `ServerApiVersion` in the plugin's `Info.plist`, the plugin claims to support servers it can't run on.
- pytest-indigo's own tests check every gated API on both sides of its version: refused on the version before, allowed from its version on.
- Plugins use the existing mark and parametrizing to cover the versions they support, for example `@pytest.mark.parametrize("indigo_api_version", ["3.6", "3.7"])`.

### Running the whole suite against several versions
Parametrizing works one test at a time. To run every test against several versions, a plugin can already parametrize the fixture in its `conftest.py`:

```python
@pytest.fixture(params=["3.4", "3.6", "3.7"])
def indigo_api_version(request):
    return request.param
```

This works, but each plugin has to know about it and maintain the list. pytest-indigo should make it a first-class option, so a plugin can test its whole supported range locally in one run instead of with a CI job matrix:

- An `--indigo-api-versions` command-line option and a matching ini option take a list of versions, such as `--indigo-api-versions=3.4,3.7`. A `pytest_generate_tests` hook parametrizes `indigo_api_version` for every test that uses it, so test ids read `test_startup[api3.4]`.
- `--indigo-api-versions=supported` runs every version in `api_versions.toml` from the plugin's `ServerApiVersion` in `Info.plist` up to the latest. When the plugin raises its minimum, the matrix follows.
- An `indigo_api_version` mark takes precedence over the fixture, so a marked test would run once per version, all at the marked version. Instead, a test that has the mark runs only once, at its marked version, and isn't parametrized.
- A test that parametrizes `indigo_api_version` itself keeps its own versions.

The matrix only catches problems when the mock enforces versions. Today only the members in `api_versions.toml` are gated, so this is most useful after `params=` gating, `api_versions.toml` and version-aware `event_data` dispatch land.

## Phase 0: Coverage audit
An earlier attempt used mypy's stubtest (`indigo_coverage.sh`). It was fragile, for two reasons:
- It analyses the mock as a static module. Our `indigo` is a `ModuleType` subclass whose attributes (`devices`, `server`, ...) only exist after `reset()`.
- It counts a method with an empty body as present, so the empty device API shows as covered.

### `python -m pytest_indigo.audit`
A replacement that uses only the standard library (`ast` and `inspect`):

1. **Read the stubs with `ast`.** Build a tree of module-level names, classes and members (methods, properties, attributes), with each method's parameters.
2. **Inspect a live `IndigoMock()`.** Resolve each stub name with `getattr(mock, name)`. Resolve annotated module attributes through their runtime type, for example `devices: DeviceList` → `type(mock.devices)`.
3. **Give each member one status:**
   - `missing`: not present on the mock.
   - `empty`: the body is only a docstring, `...` or `pass`, detected with `ast` on `inspect.getsource`.
   - `not_implemented` or `partial`: read from a `__pytest_indigo_status__` attribute that `@not_implemented` and `@partially_implemented` set on their wrappers. This needs a small change in `decorators.py`.
   - `implemented`.

   Separately, report **signature drift**: parameter names or defaults that differ from the stub.
4. **Outputs:**
   - Regenerate `INDIGO_COVERAGE.md` as a table per class, with percentages.
   - `--json` for tooling.
   - `--check` for CI: fails if any member is `empty` or `missing`, or if the committed `INDIGO_COVERAGE.md` and `INDIGO_COVERAGE.json` don't match a fresh audit, so a change in coverage shows in the pull request's diff. `--update` rewrites both.
5. **`--usage PATH`:** scan a plugin's source with `ast` for `indigo.*` attribute chains, device method calls, and hand-faked Indigo objects such as `MagicMock(deviceAction=...)`.
   - Report the APIs the plugin uses that aren't implemented, ranked by how often they are used.
   - Run it against ShellyNGMQTT and SmartRent and merge the results: APIs both plugins use come first.
   - Also report APIs that are used but **not in the stubs**. For example, the `getDeviceStateDictFor*Type` helpers, which ShellyNGMQTT calls hundreds of times, are missing from `indigo-stubs/__init__.pyi`. Report those to the Indigo team, who publish the stubs.
6. **`--scaffold`:** generate `@not_implemented` methods, with the stub's exact signatures, for every `missing` or `empty` member. After one scaffold pass, every Indigo API exists and fails with a clear message. Make `--check` required in CI at the same point.

**Stubs:** the audit reads `./indigo-stubs`, which comes from the Indigo project. `indigo-stubs/README.md` records where and when the copy was taken.

## Phase 1: Devices
Each step is roughly one PR.

### 1a. Element collections
Implement `_ElemCollection` by moving the lookup logic out of `FolderCmds`, so that `DeviceList`, and later the other lists, get it for free:
- `__getitem__`, `__contains__`, `get`, `keys`, `len`, `getName`, `getId`, by id, name or element, with Indigo's error messages.
- `iter(filter)`, `itervalues`, `iterkeys`, for the filters plugins actually use: `"self"`, `"self.<deviceTypeId>"`, `"<pluginId>"`, `"indigo.relay"` / `"indigo.dimmer"` / `"indigo.sensor"` / etc., and `"self.enabled"`.

### 1b. Device data, server copies and local copies
Give `Device` and its subclasses real backing fields, using the existing `__create__` / `_copy_from_server` pattern.
- `indigo.devices[x]` returns a copy that refers back to the server object.
- Changes to a local copy persist only through `replaceOnServer`, `replacePluginPropsOnServer` or `replaceSharedPropsOnServer`.
- `updateStateOnServer` and `updateStatesOnServer` update the server object and the caller's copy, and record `uiValue`, `decimalPlaces` and `clearErrorState`.
- Implement `setErrorStateOnServer`, `updateStateImageOnServer`, `updateTimeStampOnServer`, `stateListOrDisplayStateIdChanged` and `refreshFromServer`.
- Provide a private way to seed any property or state on the server copy, including ones that are read-only in Indigo (`coolSetpoint`, `onState`, `batteryLevel`). Test setup needs this.

### 1c. Reading the plugin bundle
The plugin bundle is already found. Parse its `Devices.xml`:
- The device `type` attribute chooses the class: `relay` → `RelayDevice`, `dimmer` → `DimmerDevice`, `sensor` → `SensorDevice`, `speedcontrol`, `thermostat`, `sprinkler`, and `custom` → `Device`. Each class gets Indigo's built-in states, such as `onOffState`, `brightnessLevel` and `sensorValue`.
- `PluginBase.getDeviceStateList` and `getDeviceDisplayStateId` work as in Indigo, driven by the XML.
- Add the `PluginBase.getDeviceStateDictFor{Number,String,BoolTrueFalse,BoolYesNo,BoolOnOff,BoolOneZero,Enum,Real,Separator}Type` helpers, plus the `devicesTypeDict` that the defaults read from.
- Updating a state that isn't in the device's state list raises, as Indigo does.

### 1d. Creating and deleting devices, and the plugin lifecycle
- `indigo.device.create` → `deviceCreated`, then `deviceStartComm` if the device is enabled and the plugin is running.
- `indigo.device.delete` → `deviceStopComm`, then `deviceDeleted`.
- `indigo.device.enable`, `changeDeviceTypeId`, `duplicate` and `moveToFolder`.
- `deviceUpdated(origDev, newDev)` for the plugin's own devices, and `didDeviceCommPropertyChange`, which decides whether a props change restarts the device with `deviceStopComm` then `deviceStartComm`.
- Exactly when Indigo fires `deviceUpdated` is an open question. Settle it against a real server before implementing (see [Checking against real Indigo](#checking-against-real-indigo)).

### 1e. Action objects
Both plugins need action objects as soon as they have devices, so these come in Phase 1:
- `BaseAction`, `DeviceAction`, `UniversalAction`, `ThermostatAction`, `SensorAction`, `SpeedControlAction`, `SprinklerAction`, `PluginAction`, with constructors for tests, for example `deviceAction=`, `thermostatAction=`, `actionMode=`, `actionValue=`, `deviceId=`.
- Indigo's device commands dispatch to the plugin when the target is a plugin device. For example, `indigo.relay.turnOn(dev)` calls `plugin.actionControlDevice(DeviceAction(...), dev)`, `indigo.thermostat.setHvacMode` calls `actionControlThermostat`, and `indigo.device.statusRequest` calls `actionControlUniversal`.

### 1f. API for tests
Design this from SmartRent's and ShellyNGMQTT's existing tests. The intended shape:

```python
def test_lock_update(plugin, create_device):
    dev = create_device(
        "lock",
        props={"smartrent-device": "101"},
        states={"jammed": False},
        start=False,
    )

    plugin.update_lock(dev, locked=True)

    assert dev.states["onOffState"] is True  # states actually change
    assert dev.last_update("lockStatus") == StateUpdate("locked", uiValue="Locked")
    assert dev.image_updates == [indigo.kStateImageSel.Locked]


def test_unknown_device_ignored(plugin, create_device):
    dev = create_device("lock", props={"smartrent-device": "999"})
    plugin.refresh()
    assert not dev.updates  # replaces updateStatesOnServer.assert_not_called()


def test_lock_action(plugin, create_device, perform_action):
    dev = create_device("lock")
    perform_action(dev, indigo.kDeviceAction.Lock)  # dispatches to actionControlDevice
```

- **`create_device(type_id, props=, states=, start=True, **properties)`** goes through the real `indigo.device.create` path for the plugin under test. With `start=False` the device is stored but `deviceStartComm` is not called, for tests that drive the lifecycle themselves.
- **History:** a record of state, image, error-state and props updates per device. pytest-indigo owns this record, so the plugin under test can't see it or depend on it.
- **`perform_action`** builds the right action object and dispatches it the way Indigo does.

The PR that lands 1f also ports a set of SmartRent's lock and thermostat tests and some ShellyNGMQTT device tests onto it.

### 1g. Plugin threads at teardown
SmartRent's conftest joins the plugin's asyncio thread so pytest doesn't hang. The `plugin` fixture should handle this. At teardown it will:
- call `shutdown()` if `startup()` was called;
- set `stopThread`;
- warn when non-daemon threads the plugin started are still running.

## Phase 2: Plugin runtime
Every plugin has a concurrent thread and configuration dialogs, so these come before the more specialised APIs.

### 2a. `runConcurrentThread` and time
Most plugins do periodic work in `runConcurrentThread`, a loop around `self.sleep()` that Indigo ends by raising `StopThread`. Testing it today means running it on a thread and trying to stop it, which is slow and timing-dependent.

```python
def test_checks_once_per_interval(plugin, run_concurrent_thread, indigo_clock):
    plugin.pluginPrefs["checkIntervalHours"] = "6"

    run_concurrent_thread(until=indigo_clock.now() + timedelta(hours=13))

    assert plugin.check_count == 3  # at 0h, 6h and 12h
```

- `PluginBase.sleep()` advances a test clock instead of blocking.
- `run_concurrent_thread(iterations=, until=)` runs the loop on the test thread and stops it with `StopThread`, either after a number of sleeps or when the clock passes a time.
- `indigo_clock` controls `indigo.server.getTime()`, `self.sleep()`, and `calculateSunrise` / `calculateSunset`. For plugin code that reads `datetime.now()` directly, document how to combine it with `time-machine` or `freezegun`.

### 2b. Config UI dialogs
Indigo drives every configuration dialog the same way, whether it is defined in `PluginConfig.xml`, `Devices.xml`, `Actions.xml`, `Events.xml` or `MenuItems.xml`:
- it gets the starting values;
- it fills dynamic `List`s from plugin methods;
- it calls `CallbackMethod`s when fields change;
- it validates, saves, then calls `closed...ConfigUi`.

Plugins currently test these callbacks by calling them by hand, with dicts that may not match what Indigo sends.

```python
def test_version_menu_follows_plugin(plugin, config_ui):
    dialog = config_ui.action("updateToVersion")

    dialog.set("plugin", "com.example.weather")  # runs the field's CallbackMethod
    assert dialog.list_items("version") == [
        ("1.3.0", "1.3.0"),
        ("1.2.0", "1.2.0 (installed)"),
    ]

    dialog.set("version", "1.3.0")
    dialog.save()  # validate, then closed...ConfigUi; raises with the errors if validation fails
```

There are `config_ui.plugin_prefs()`, `.device()`, `.device_factory()`, `.action()`, `.event()` and `.menu()`. They follow the XML's visibility and enabled bindings, `dynamicReload`, `<Template>` imports, and Indigo's built-in lists.

## Phase 3: Triggers, actions and other plugins
- **Triggers:** parse `Events.xml`; add `indigo.triggers` / `TriggerList`, `PluginEventTrigger`, `triggerStartProcessing` / `triggerStopProcessing`, and `indigo.trigger.execute`. Then add test helpers, described in [Trigger and action group test helpers](#trigger-and-action-group-test-helpers).
- **Action groups:** `indigo.actionGroup.execute`, with `event_data` gated to 3.7. It comes with triggers so that the two share the same test helpers.
- **Variables:** `indigo.variables` / `indigo.variable` (`create`, `updateValue`, ...), `variableUpdated` callbacks after `subscribeToChanges()`, a `create_variable` fixture and a value history. These were planned for after 1.0, but PluginUpdater needs them early: before API 3.7 it writes its notification to variables, then fires the trigger.
- **Plugin actions:** parse `Actions.xml` and `MenuItems.xml`; `executeAction` dispatches `PluginAction` to the plugin's callback methods. On API 3.7 and newer, callbacks also receive `event_data` (see [What Indigo passes to the plugin](#versions-also-change-what-indigo-passes-to-the-plugin)).
- **Install folder and other plugins:** see [3a](#3a-install-folder-and-other-plugins).
- **HTTP requests:** see [3b](#3b-http-requests).
- **Broadcasts and emails:** `indigo.server.subscribeToBroadcast` and `broadcastToSubscribers`, with a helper that delivers a broadcast to the plugin in a test. `indigo.server.sendEmailTo` is recorded, with an assertion helper.
- **Device groups:** `getGroupList`, `groupWithDevice` and `ungroupDevice`, replacing today's partial version that always returns `[]`. With [config UI dialogs](#2b-config-ui-dialogs), this makes the device factory testable.

### 3a. Install folder and other plugins
PluginUpdater scans the install folder, reads plugin bundles, and restarts plugins. ShellyNGMQTT checks other plugins with `getPlugin`.

```python
def test_restarts_after_swap(plugin, indigo_install):
    weather = indigo_install.add_plugin("com.example.weather", version="1.2.0")

    plugin.install_update("com.example.weather", "1.3.0")

    assert weather.restarts == 1
```

- The `indigo_install` fixture creates a temporary install folder, and points `getInstallFolderPath()` and `getLogsFolderPath()` into it.
- `add_plugin(...)` writes a minimal `.indigoPlugin` bundle, with a real `Info.plist`, into `Plugins/` or `Plugins (Disabled)/`.
- `getPluginList()` and `getPlugin(id)` read the bundles on disk, so a swap by the test or by the plugin shows up on the next call.
- `restart`, enable, disable and `executeAction` are recorded per plugin. Restarting the plugin under test is recorded, not performed.

### 3b. HTTP requests
Plugins serve pages and JSON at `/message/<plugin id>/<action id>/`. The web server calls a hidden plugin action with the request in `action.props`, and returns the action's reply dict. PluginUpdater's CSRF, `Origin` and confirmation-token checks need tests that send real-looking requests.

```python
def test_post_without_csrf_token_rejected(plugin, http_request):
    reply = http_request(
        "POST", "/message/com.example.updater/api/install", json={"plugin": "x"}
    )

    assert reply.status == 403
```

Before building it, confirm exactly what goes into `action.props` and what the reply dict may contain, against the Indigo Web Server documentation and a real server.

### Trigger and action group test helpers
Tests need to say "this trigger ran, with these parameters, this many times" without patching `indigo.trigger.execute`. Every `indigo.trigger.execute` and `indigo.actionGroup.execute` call is recorded with the element's id and the call's arguments (`ignoreConditions` for triggers, `event_data` for action groups). The record belongs to pytest-indigo, so the plugin can't see it.

```python
def test_button_press_fires_trigger(
    plugin, create_device, create_trigger, executed_triggers
):
    dev = create_device("shellyBluButton1")
    single = create_trigger(
        "buttonPressed", props={"device": str(dev.id), "press": "single"}
    )
    double = create_trigger(
        "buttonPressed", props={"device": str(dev.id), "press": "double"}
    )

    plugin.handle_button(dev, "single_push")

    executed_triggers.assert_executed(single)  # exactly once by default
    executed_triggers.assert_executed(single, times=1, ignoreConditions=False)
    executed_triggers.assert_not_executed(double)
    assert executed_triggers.count(single) == 1
    assert executed_triggers.calls == [Execution(single.id, ignoreConditions=False)]
```

`event_data` is gated by API version (see [Gating parameters](#gating-parameters-not-just-functions)). On 3.6 or older, an `execute` call that passes it raises `ApiVersionException` and is not recorded. A plugin that supports servers on both sides of 3.7 should test both: that it passes `event_data` when the server supports it, and that it leaves it out when the server doesn't.

```python
@pytest.mark.indigo_api_version("3.7")
def test_scene_passes_event_data(plugin, create_action_group, executed_action_groups):
    scene = create_action_group("Evening Scene")

    plugin.run_scene("Evening Scene", source="button")

    executed_action_groups.assert_executed(scene, event_data={"source": "button"})


@pytest.mark.indigo_api_version("3.6")
def test_scene_on_old_server(plugin, create_action_group, executed_action_groups):
    scene = create_action_group("Evening Scene")

    # Raises ApiVersionException if the plugin passes event_data
    plugin.run_scene("Evening Scene", source="button")

    executed_action_groups.assert_executed(scene, event_data=None)
```

The same version split applies in the other direction. When the mock dispatches a plugin action, `perform_action(..., event_data={...})` passes `event_data` to the callback on 3.7 and newer, and leaves it out on 3.6 and older. This tests that the plugin's callbacks work with and without it.

- **`create_trigger(event_type_id, props=, enabled=True, start=True)`** creates a `PluginEventTrigger` owned by the plugin under test. It checks `event_type_id` against `Events.xml`, then calls `triggerStartProcessing` unless `start=False`. This fills the plugin's own trigger registry, such as ShellyNGMQTT's `activePlugin.triggers`.
- **`create_action_group(name)`** creates an action group in `indigo.actionGroups`.
- **`executed_triggers`** and **`executed_action_groups`** are per-test records of executions, with the same interface:
  - `assert_executed(elem, times=1, **params)` passes when the element ran exactly `times` times. When `params` are given, only calls with those parameters count. `times=None` means "at least once".
  - `assert_not_executed(elem)`.
  - `count(elem, **params)`.
  - `calls`: the ordered list, for asserting the order of executions.

  An element can be given as the object, an id or a name, as with `indigo.triggers[...]`. A failed assertion's message lists the calls that were recorded.
- Executing a disabled trigger, or one that has been deleted, behaves as it does in Indigo. Which behaviour that is, raise or silently skip, should be confirmed against real Indigo first.
- Executions are recorded in the order they are made, from any thread. Code that executes triggers from the plugin's asyncio or MQTT threads can be tested after waiting for that work, as SmartRent's `submitted` fixture does.

## Phase 4: The rest of the API (after 1.0)
The rest of `ActionGroupCmds`, `schedules` (PluginUpdater's planned "managed schedule" uses them), `controlPages`, and the 3.9 tag APIs, in the order that `--usage` across the other Lionsheep plugins (Frigate, HomeStatus, ShellyMQTT, ...) suggests. The protocol interfaces (`insteon`, `x10`, `zwave`) stay `@not_implemented` until a plugin needs them.

## Supporting work
### Downstream CI
Add a CI job that runs the ShellyNGMQTT and SmartRent test suites against the pytest-indigo branch, and PluginUpdater's once it has tests. A change to device behaviour is then tested against real plugin tests before release.

### Checking against real Indigo
Some behaviours can't be read from the stubs: error messages, callback order, when `deviceUpdated` fires, and what an invalid state update does. A small probe plugin, in the style of `indigo-stubs-generator`, would run scripted scenarios on a real Indigo server and write the results to fixture files. pytest-indigo's own tests would then check the mock against those files. This is lower priority than Phases 0 and 1, but it is the long-term answer to whether the mock behaves like Indigo.

## Order of work
1. Phase 0: audit, then `--usage` on ShellyNGMQTT and SmartRent, then `--scaffold`, then make `--check` required in CI. Extend `@min_api_version` with `params=` and start `api_versions.toml` at the same time, so the audit can report versions from the start. Add `--indigo-api-versions` once the version map has entries to derive `supported` from.
2. Phase 1a → 1g, ported tests landing with 1f.
3. Phase 2: the concurrent thread, then config UI dialogs.
4. Phase 3, ordered by the merged usage report and by what PluginUpdater is building at the time.
5. Phase 4, and checks against real Indigo, as needed.

By the end of Phase 1, ShellyNGMQTT can test `deviceStartComm` and its state updates without fakes, and SmartRent can delete `make_device`, `state_updates` and its thread-joining fixture. By the end of Phase 3, PluginUpdater can be built test-first, from inventory scanning through to its web UI.
