from __future__ import annotations

from pytest_indigo.decorators import not_implemented
from pytest_indigo.indigo.base import ElemKey


class InsteonCmd:
    """
    Represents an INSTEON command (incoming or outgoing).
    Defined in CInstnInterfaceCmd_pyglue.cpp.
    """

    @property
    @not_implemented
    def address(self) -> str:
        """INSTEON device address string (e.g. "AA.BB.CC")."""

    @property
    @not_implemented
    def cmdSuccess(self) -> bool:
        """True if the command completed successfully."""

    @property
    @not_implemented
    def cmdFunc(self) -> int:
        """INSTEON command function byte."""

    @property
    @not_implemented
    def cmdValue(self) -> int:
        """INSTEON command value byte."""

    @property
    @not_implemented
    def cmdScene(self) -> int:
        """INSTEON scene number (0 if not a scene command)."""

    @property
    @not_implemented
    def cmdBytes(self) -> bytes:
        """Raw command bytes."""

    @property
    @not_implemented
    def ackValue(self) -> int:
        """ACK value returned by device."""

    @property
    @not_implemented
    def replyBytes(self) -> bytes:
        """Raw reply bytes from device."""


class InsteonCmdInterface:
    """
    INSTEON protocol command interface (``indigo.insteon``).
    Defined in CInstnInterfaceCmd_pyglue.cpp.
    """

    @not_implemented
    def subscribeToIncoming(self) -> None:
        """Subscribe to incoming INSTEON commands. Calls insteonCmdIncoming() on plugin."""

    @not_implemented
    def subscribeToOutgoing(self) -> None:
        """Subscribe to outgoing INSTEON commands. Calls insteonCmdOutgoing() on plugin."""

    @not_implemented
    def sendSceneOn(self, sceneNum: int, suppressLogging: bool = False) -> None:
        """Send Scene On command."""

    @not_implemented
    def sendSceneOff(self, sceneNum: int, suppressLogging: bool = False) -> None:
        """Send Scene Off command."""

    @not_implemented
    def sendSceneFastOn(self, sceneNum: int, suppressLogging: bool = False) -> None:
        """Send Scene Fast On command."""

    @not_implemented
    def sendSceneFastOff(self, sceneNum: int, suppressLogging: bool = False) -> None:
        """Send Scene Fast Off command."""

    @not_implemented
    def sendSceneIncrease(self, sceneNum: int, suppressLogging: bool = False) -> None:
        """Send Scene Increase (brighten) command."""

    @not_implemented
    def sendSceneDecrease(self, sceneNum: int, suppressLogging: bool = False) -> None:
        """Send Scene Decrease (dim) command."""

    @not_implemented
    def sendStatusRequest(
        self, deviceId: ElemKey, suppressLogging: bool = False
    ) -> None:
        """Send status request to an INSTEON device."""

    @not_implemented
    def sendRaw(
        self, deviceId: ElemKey, cmd1: int, cmd2: int = 0, suppressLogging: bool = False
    ) -> None:
        """Send a raw INSTEON standard-length command."""

    @not_implemented
    def sendRawExtended(
        self,
        deviceId: ElemKey,
        cmd1: int,
        cmd2: int = 0,
        extendedData: bytes | None = None,
        suppressLogging: bool = False,
    ) -> None:
        """Send a raw INSTEON extended-length command."""

    @not_implemented
    def sendRemotePeek(
        self, deviceId: ElemKey, address: int, suppressLogging: bool = False
    ) -> None:
        """Send remote peek command to read INSTEON device memory."""

    @not_implemented
    def sendRemotePoke(
        self, deviceId: ElemKey, address: int, value: int, suppressLogging: bool = False
    ) -> None:
        """Send remote poke command to write INSTEON device memory."""


class X10Cmd:
    """
    Represents an X10 command (incoming or outgoing).
    Defined in CX10InterfaceCmd_pyglue.cpp.
    """

    @property
    @not_implemented
    def address(self) -> str:
        """X10 device address string."""

    @property
    @not_implemented
    def cmdSuccess(self) -> bool:
        """True if the command succeeded."""

    @property
    @not_implemented
    def cmdType(self) -> int:
        """X10 command type."""

    @property
    @not_implemented
    def x10Func(self) -> int:
        """X10 function code."""

    @property
    @not_implemented
    def x10DimBrightenVal(self) -> int:
        """Dim/brighten amount value."""

    @property
    @not_implemented
    def x10PresetVal(self) -> int:
        """Preset dim value."""

    @property
    @not_implemented
    def x10ExtendedData(self) -> bytes:
        """Extended data bytes."""

    @property
    @not_implemented
    def avFunc(self) -> int:
        """AV function code."""

    @property
    @not_implemented
    def secFunc(self) -> int:
        """Security function code."""

    @property
    @not_implemented
    def secCodeId(self) -> int:
        """Security code ID."""


class X10CmdInterface:
    """
    X10 protocol command interface (``indigo.x10``).
    Defined in CX10InterfaceCmd_pyglue.cpp.
    """

    @not_implemented
    def subscribeToIncoming(self) -> None:
        """Subscribe to incoming X10 commands. Calls x10CmdIncoming() on plugin."""

    @not_implemented
    def subscribeToOutgoing(self) -> None:
        """Subscribe to outgoing X10 commands. Calls x10CmdOutgoing() on plugin."""

    @not_implemented
    def sendOn(self, deviceId: ElemKey, suppressLogging: bool = False) -> None:
        """Send X10 On command."""

    @not_implemented
    def sendOff(self, deviceId: ElemKey, suppressLogging: bool = False) -> None:
        """Send X10 Off command."""

    @not_implemented
    def sendBrighten(
        self, deviceId: ElemKey, brightenBy: int, suppressLogging: bool = False
    ) -> None:
        """Send X10 Brighten command."""

    @not_implemented
    def sendDim(
        self, deviceId: ElemKey, dimBy: int, suppressLogging: bool = False
    ) -> None:
        """Send X10 Dim command."""

    @not_implemented
    def sendPreset(
        self, deviceId: ElemKey, presetVal: int, suppressLogging: bool = False
    ) -> None:
        """Send X10 Preset Dim command."""

    @not_implemented
    def sendExtended(
        self, deviceId: ElemKey, extendedData: bytes, suppressLogging: bool = False
    ) -> None:
        """Send X10 Extended command."""

    @not_implemented
    def sendStatusRequest(
        self, deviceId: ElemKey, suppressLogging: bool = False
    ) -> None:
        """Send X10 status request."""

    @not_implemented
    def sendAllUnitsOff(self, houseCode: str, suppressLogging: bool = False) -> None:
        """Send X10 All Units Off command for the given house code."""

    @not_implemented
    def sendAllUnitsOn(self, houseCode: str, suppressLogging: bool = False) -> None:
        """Send X10 All Units On command for the given house code."""

    @not_implemented
    def sendAllLightsOff(self, houseCode: str, suppressLogging: bool = False) -> None:
        """Send X10 All Lights Off command for the given house code."""

    @not_implemented
    def sendAllLightsOn(self, houseCode: str, suppressLogging: bool = False) -> None:
        """Send X10 All Lights On command for the given house code."""


class ZWaveInterface:
    """
    Z-Wave protocol command interface (``indigo.zwave``).
    Defined in CZWaveInterface_pyglue.cpp.
    """

    @not_implemented
    def subscribeToIncoming(self) -> None:
        """Subscribe to incoming Z-Wave commands. Calls zwaveCmdIncoming() on plugin."""

    @not_implemented
    def subscribeToOutgoing(self) -> None:
        """Subscribe to outgoing Z-Wave commands. Calls zwaveCmdOutgoing() on plugin."""

    @not_implemented
    def isEnabled(self) -> bool:
        """Return True if the Z-Wave interface is enabled."""

    @not_implemented
    def sendConfigParm(
        self,
        deviceId: ElemKey,
        paramIndex: int,
        paramSize: int,
        paramValue: int,
        suppressLogging: bool = False,
    ) -> None:
        """Send a Z-Wave configuration parameter to a device."""

    @not_implemented
    def sendRaw(
        self,
        deviceId: ElemKey,
        cmdClass: int,
        cmd: int,
        cmdBytes: bytes | None = None,
        suppressLogging: bool = False,
    ) -> None:
        """Send a raw Z-Wave command to a device."""

    @not_implemented
    def enterInclusionMode(self, suppressLogging: bool = False) -> None:
        """Put the Z-Wave controller into inclusion mode."""

    @not_implemented
    def enterExclusionMode(self, suppressLogging: bool = False) -> None:
        """Put the Z-Wave controller into exclusion mode."""

    @not_implemented
    def exitInclusionExclusionMode(self, suppressLogging: bool = False) -> None:
        """Exit inclusion/exclusion mode."""

    @not_implemented
    def startNetworkOptimize(self, suppressLogging: bool = False) -> None:
        """Start Z-Wave network optimization."""

    @not_implemented
    def stopNetworkOptimize(self, suppressLogging: bool = False) -> None:
        """Stop Z-Wave network optimization."""
