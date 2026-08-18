"""Minimal wrapper around the Hikrobot MVS Python SDK."""

from __future__ import annotations

import ctypes
import logging
import subprocess
import sys
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from sdk_loader import import_mv_sdk, load_mvs_config
from sdk_runtime import acquire_sdk, release_sdk

logger = logging.getLogger(__name__)

mv = import_mv_sdk()

PIXEL_FORMAT_BAYER_RG8 = mv.PixelType_Gvsp_BayerRG8
PIXEL_FORMAT_RGB8 = mv.PixelType_Gvsp_RGB8_Packed

BAYER_TO_BGR = {
    mv.PixelType_Gvsp_BayerRG8: cv2.COLOR_BayerRG2BGR,
    mv.PixelType_Gvsp_BayerGR8: cv2.COLOR_BayerGR2BGR,
    mv.PixelType_Gvsp_BayerGB8: cv2.COLOR_BayerGB2BGR,
    mv.PixelType_Gvsp_BayerBG8: cv2.COLOR_BayerBG2BGR,
}

_PIXEL_FORMAT_NAMES = {
    mv.PixelType_Gvsp_BGR8_Packed: "BGR8_Packed",
    mv.PixelType_Gvsp_RGB8_Packed: "RGB8_Packed",
    mv.PixelType_Gvsp_Mono8: "Mono8",
    mv.PixelType_Gvsp_BayerRG8: "BayerRG8",
    mv.PixelType_Gvsp_BayerGR8: "BayerGR8",
    mv.PixelType_Gvsp_BayerGB8: "BayerGB8",
    mv.PixelType_Gvsp_BayerBG8: "BayerBG8",
}


def describe_pixel_format(pixel_type: int) -> str:
    return _PIXEL_FORMAT_NAMES.get(pixel_type, f"Unknown(0x{pixel_type:x})")


def describe_bgr_conversion(pixel_type: int) -> str:
    if pixel_type == mv.PixelType_Gvsp_BGR8_Packed:
        return "copy (already BGR8_Packed)"
    if pixel_type == mv.PixelType_Gvsp_RGB8_Packed:
        return "cv2.cvtColor RGB8 -> BGR"
    if pixel_type == mv.PixelType_Gvsp_Mono8:
        return "cv2.cvtColor Mono8 -> BGR"
    if pixel_type in BAYER_TO_BGR:
        return f"cv2.cvtColor {describe_pixel_format(pixel_type)} -> BGR"
    return "MV_CC_ConvertPixelType (SDK) -> BGR8_Packed"


class _MvccFloatValue(ctypes.Structure):
    _fields_ = [
        ("fCurValue", ctypes.c_float),
        ("fMax", ctypes.c_float),
        ("fMin", ctypes.c_float),
        ("nReserved", ctypes.c_uint * 4),
    ]


_DEVICE_LAYER_TYPES = (
    mv.MV_GIGE_DEVICE
    | mv.MV_USB_DEVICE
    | mv.MV_GENTL_GIGE_DEVICE
    | mv.MV_GENTL_CAMERALINK_DEVICE
    | mv.MV_GENTL_CXP_DEVICE
    | mv.MV_GENTL_XOF_DEVICE
)


@dataclass
class DeviceInfo:
    index: int
    model_name: str
    serial_number: str
    transport: str
    ip_address: Optional[str] = None
    subnet_mask: Optional[str] = None
    gateway: Optional[str] = None
    net_export_ip: Optional[str] = None
    host_ip: Optional[str] = None
    user_defined_name: Optional[str] = None


@dataclass(frozen=True)
class RawFrame:
    """One frame copied from the SDK buffer before ``FreeImageBuffer``."""

    data: np.ndarray
    width: int
    height: int
    pixel_type: int

    @property
    def frame_len(self) -> int:
        return int(self.data.nbytes)


def _decode_gige_ip(device_info: mv.MV_CC_DEVICE_INFO) -> str:
    ip = device_info.SpecialInfo.stGigEInfo.nCurrentIp
    return _decode_gige_ip_from_int(ip)


def _decode_gige_ip_from_int(ip: int) -> str:
    return ".".join(str((ip >> shift) & 0xFF) for shift in (24, 16, 8, 0))


def _decode_model_name(raw_name) -> str:
    return "".join(chr(value) for value in raw_name if value != 0)


def _decode_serial_number(raw_serial) -> str:
    return "".join(chr(value) for value in raw_serial if value != 0)


def _ip_to_int(ip: str) -> int:
    parts = [int(part) for part in ip.split(".")]
    if len(parts) != 4:
        raise ValueError(f"Invalid IPv4 address: {ip!r}")
    return (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]


def _build_direct_gige_device(camera_ip: str, net_export_ip: str) -> mv.MV_CC_DEVICE_INFO:
    st_dev_info = mv.MV_CC_DEVICE_INFO()
    st_gige_info = mv.MV_GIGE_DEVICE_INFO()
    st_gige_info.nCurrentIp = _ip_to_int(camera_ip)
    st_gige_info.nNetExport = _ip_to_int(net_export_ip)
    st_dev_info.nTLayerType = mv.MV_GIGE_DEVICE
    st_dev_info.SpecialInfo.stGigEInfo = st_gige_info
    return st_dev_info


def _is_gige_device(dev_info: mv.MV_CC_DEVICE_INFO) -> bool:
    return dev_info.nTLayerType in (mv.MV_GIGE_DEVICE, mv.MV_GENTL_GIGE_DEVICE)


_MVS_ERROR_HINTS: dict[int, str] = {
    0x80000203: "Camera is already opened by MVS client or another program.",
    0x80000204: "Camera is busy or the network link is down.",
    0x8000020C: "GigE control channel timed out. Check cable, subnet, and firewall.",
    0x80000213: "Failed to send UDP control packet. Check PC NIC, subnet, and firewall.",
    0x80000214: (
        "Failed to receive UDP response from camera. "
        "Check subnet, firewall, switch, and that only one app owns the camera."
    ),
    0x80000215: "Failed to establish UDP connection to the camera.",
    0x80000221: "Camera IP conflict detected on the network.",
    0x80000020: "Camera is offline.",
    0x80000028: "Camera or stream resource is already in use.",
}


def _lookup_mvs_error_name(code: int) -> Optional[str]:
    try:
        import MvErrorDefine_const as err_defs
    except ImportError:
        return None

    for name in dir(err_defs):
        if not name.startswith("MV_"):
            continue
        value = getattr(err_defs, name, None)
        if isinstance(value, int) and value == code:
            return name
    return None


def describe_mvs_error(code: int) -> str:
    name = _lookup_mvs_error_name(code) or "UNKNOWN_MVS_ERROR"
    hint = _MVS_ERROR_HINTS.get(code, "See MVS SDK MvErrorDefine.h for details.")
    return f"{name} (0x{code & 0xFFFFFFFF:08x}): {hint}"


def format_device_debug(device: DeviceInfo, prefix: str = "  ") -> str:
    lines = [
        f"{prefix}[{device.index}] {device.model_name}",
        f"{prefix}  transport: {device.transport}",
        f"{prefix}  serial:    {device.serial_number}",
    ]
    if device.user_defined_name:
        lines.append(f"{prefix}  user name: {device.user_defined_name}")
    if device.ip_address:
        lines.append(f"{prefix}  camera ip: {device.ip_address}")
    if device.subnet_mask:
        lines.append(f"{prefix}  subnet:    {device.subnet_mask}")
    if device.gateway:
        lines.append(f"{prefix}  gateway:   {device.gateway}")
    if device.net_export_ip:
        lines.append(f"{prefix}  net export:{device.net_export_ip}")
    if device.host_ip and device.host_ip != "0.0.0.0":
        lines.append(
            f"{prefix}  host ip:   {device.host_ip} "
            "(another app may already be using this camera)"
        )
    return "\n".join(lines)


def connection_diagnostics() -> str:
    return _connection_diagnostics()


def _connection_diagnostics() -> str:
    lines = [
        "Troubleshooting:",
        "  1) Close the MVS client before running Python.",
        "  2) Check camera power, cable, and that the PC NIC linked to the camera is Up.",
        "  3) GigE: PC and camera must be on the same subnet.",
    ]

    config = load_mvs_config()
    camera_ip = config.get("camera_ip")
    net_export_ip = config.get("net_export_ip")
    if camera_ip and net_export_ip:
        lines.append(
            f"  4) Direct IP mode is configured ({camera_ip} via {net_export_ip})."
        )
    else:
        lines.extend(
            [
                "  4) If auto-discovery fails, set camera_ip and net_export_ip in mvs_config.json",
                "     or run: python capture.py --camera-ip <cam_ip> --net-export-ip <pc_ip>",
            ]
        )

    if sys.platform == "win32":
        try:
            result = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "Get-NetAdapter | Where-Object { $_.MediaType -eq '802.3' } "
                    "| Select-Object Name, Status, LinkSpeed "
                    "| Format-Table -HideTableHeaders | Out-String -Width 200",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            output = result.stdout.strip()
            if output:
                lines.append("Detected Ethernet adapters:")
                lines.extend(f"    {row}" for row in output.splitlines() if row.strip())
        except (OSError, subprocess.SubprocessError):
            pass

    return "\n".join(lines)


class HikCamera:
    """Open one Hikrobot camera and grab BGR frames as numpy arrays."""

    def __init__(
        self,
        device_index: Optional[int] = None,
        serial_number: Optional[str] = None,
        camera_ip: Optional[str] = None,
        net_export_ip: Optional[str] = None,
    ) -> None:
        if device_index is None and not serial_number and not camera_ip:
            device_index = 0
        if device_index is not None and serial_number:
            raise ValueError("Use either device_index or serial_number, not both")

        config = load_mvs_config()
        self.device_index = device_index
        self.serial_number = serial_number
        use_enumerated_target = device_index is not None or bool(serial_number)
        if camera_ip is not None:
            self.camera_ip = camera_ip or None
        elif use_enumerated_target:
            self.camera_ip = None
        else:
            self.camera_ip = config.get("camera_ip") or None

        if net_export_ip is not None:
            self.net_export_ip = net_export_ip or None
        elif use_enumerated_target:
            self.net_export_ip = None
        else:
            self.net_export_ip = config.get("net_export_ip") or None
        self._enum_timeout_ms = int(config.get("enum_timeout_ms", "1000"))
        self._gige_packet_delay = int(config.get("gige_packet_delay", "0"))
        self._gige_stagger_delay = int(config.get("gige_stagger_delay", "0"))
        self._gige_image_node_num = int(config.get("gige_image_node_num", "5"))
        self._gige_warmup_frames = int(config.get("gige_warmup_frames", "0"))
        self._is_gige = False
        self._software_trigger = False
        self._use_direct_ip = bool(self.camera_ip and self.net_export_ip)
        self._cam = mv.MvCamera()
        self._opened = False
        self._grabbing = False
        self._sdk_acquired = False
        self._logged_first_frame_format = False

    @staticmethod
    def list_devices() -> list[DeviceInfo]:
        acquire_sdk()
        try:
            return HikCamera._enum_devices()
        finally:
            release_sdk()

    @staticmethod
    def _configure_enum_timeout(timeout_ms: int) -> None:
        if not hasattr(mv.MvCamera, "MV_GIGE_SetEnumDevTimeout"):
            return
        ret = mv.MvCamera.MV_GIGE_SetEnumDevTimeout(timeout_ms)
        if ret != 0:
            logger.debug("MV_GIGE_SetEnumDevTimeout failed: 0x%x", ret)

    @staticmethod
    def _enum_devices(timeout_ms: int = 1000) -> list[DeviceInfo]:
        HikCamera._configure_enum_timeout(timeout_ms)

        device_list = mv.MV_CC_DEVICE_INFO_LIST()
        ret = mv.MvCamera.MV_CC_EnumDevices(_DEVICE_LAYER_TYPES, device_list)
        if ret != 0:
            raise RuntimeError(f"EnumDevices failed: 0x{ret:x}")

        devices: list[DeviceInfo] = []
        for index in range(device_list.nDeviceNum):
            dev_info = ctypes.cast(
                device_list.pDeviceInfo[index],
                ctypes.POINTER(mv.MV_CC_DEVICE_INFO),
            ).contents
            devices.append(HikCamera._device_info_to_record(index, dev_info))
        return devices

    def open(
        self,
        exposure_us: Optional[float] = None,
        gain: Optional[float] = None,
        pixel_format: Optional[int] = None,
        gige_stagger_index: int = 0,
        *,
        software_trigger: bool = False,
    ) -> None:
        if self._opened:
            return

        if not self._sdk_acquired:
            acquire_sdk()
            self._sdk_acquired = True

        dev_info = self._resolve_device_info()
        self._is_gige = _is_gige_device(dev_info)

        ret = self._cam.MV_CC_CreateHandle(dev_info)
        if ret != 0:
            raise RuntimeError(f"CreateHandle failed: 0x{ret:x}")

        ret = self._cam.MV_CC_OpenDevice(mv.MV_ACCESS_Exclusive, 0)
        if ret != 0:
            self._cam.MV_CC_DestroyHandle()
            raise RuntimeError(f"OpenDevice failed: {describe_mvs_error(ret)}")

        if self._is_gige:
            self._configure_gige_stream(gige_stagger_index)

        self._software_trigger = software_trigger
        if software_trigger:
            ret = self._cam.MV_CC_SetEnumValue("TriggerMode", mv.MV_TRIGGER_MODE_ON)
            if ret != 0:
                self.close()
                raise RuntimeError(f"Set TriggerMode ON failed: 0x{ret:x}")
            ret = self._cam.MV_CC_SetEnumValue(
                "TriggerSource", mv.MV_TRIGGER_SOURCE_SOFTWARE
            )
            if ret != 0:
                self.close()
                raise RuntimeError(f"Set TriggerSource failed: 0x{ret:x}")
        else:
            ret = self._cam.MV_CC_SetEnumValue("TriggerMode", mv.MV_TRIGGER_MODE_OFF)
            if ret != 0:
                self.close()
                raise RuntimeError(f"Set TriggerMode failed: 0x{ret:x}")

        if pixel_format is not None:
            ret = self._cam.MV_CC_SetEnumValue("PixelFormat", pixel_format)
            if ret != 0:
                logger.warning(
                    "Set PixelFormat to 0x%x failed: 0x%x", pixel_format, ret
                )

        self._opened = True
        try:
            if exposure_us is not None:
                self.set_exposure_us(exposure_us)

            if gain is not None:
                self.set_gain(gain)
        except RuntimeError:
            self.close()
            raise

    def _ensure_manual_exposure_gain_mode(self) -> None:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        for name in ("ExposureAuto", "GainAuto"):
            ret = self._cam.MV_CC_SetEnumValue(name, 0)
            if ret != 0:
                logger.warning("Set %s OFF failed: 0x%x", name, ret)

    def set_exposure_us(self, exposure_us: float) -> None:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        self._ensure_manual_exposure_gain_mode()
        ret = self._cam.MV_CC_SetFloatValue("ExposureTime", float(exposure_us))
        if ret != 0:
            raise RuntimeError(f"Set ExposureTime failed: 0x{ret:x}")

    def set_gain(self, gain: float) -> None:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        self._ensure_manual_exposure_gain_mode()
        ret = self._cam.MV_CC_SetFloatValue("Gain", float(gain))
        if ret != 0:
            raise RuntimeError(f"Set Gain failed: 0x{ret:x}")

    def get_exposure_us(self) -> float:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        return self._get_float_param("ExposureTime")

    def get_gain(self) -> float:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        return self._get_float_param("Gain")

    def get_exposure_limits(self) -> tuple[float, float]:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        return self._get_float_limits("ExposureTime")

    def get_gain_limits(self) -> tuple[float, float]:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        return self._get_float_limits("Gain")

    def _get_float_param(self, name: str) -> float:
        st_value = _MvccFloatValue()
        ctypes.memset(ctypes.byref(st_value), 0, ctypes.sizeof(st_value))
        ret = self._cam.MV_CC_GetFloatValue(name, st_value)
        if ret != 0:
            raise RuntimeError(f"GetFloatValue({name}) failed: 0x{ret:x}")
        return float(st_value.fCurValue)

    def _get_float_limits(self, name: str) -> tuple[float, float]:
        st_value = _MvccFloatValue()
        ctypes.memset(ctypes.byref(st_value), 0, ctypes.sizeof(st_value))
        ret = self._cam.MV_CC_GetFloatValue(name, st_value)
        if ret != 0:
            raise RuntimeError(f"GetFloatValue({name}) failed: 0x{ret:x}")
        return float(st_value.fMin), float(st_value.fMax)

    def _configure_gige_stream(self, stagger_index: int) -> None:
        packet_size = self._cam.MV_CC_GetOptimalPacketSize()
        if int(packet_size) > 0:
            ret = self._cam.MV_CC_SetIntValue("GevSCPSPacketSize", packet_size)
            if ret != 0:
                logger.warning("Set GevSCPSPacketSize failed: 0x%x", ret)
        else:
            logger.warning("GetOptimalPacketSize failed: 0x%x", packet_size)

        packet_delay = self._gige_packet_delay + stagger_index * self._gige_stagger_delay
        ret = self._cam.MV_CC_SetIntValue("GevSCPD", packet_delay)
        if ret != 0:
            logger.warning("Set GevSCPD failed: 0x%x", ret)
        else:
            logger.info("GevSCPD set to %d (stagger index %d)", packet_delay, stagger_index)

        if self._gige_image_node_num > 0:
            ret = self._cam.MV_CC_SetImageNodeNum(self._gige_image_node_num)
            if ret != 0:
                logger.warning("SetImageNodeNum(%d) failed: 0x%x", self._gige_image_node_num, ret)

    def _resolve_device_info(self) -> mv.MV_CC_DEVICE_INFO:
        if self._use_direct_ip:
            assert self.camera_ip is not None
            assert self.net_export_ip is not None
            logger.info(
                "Using direct GigE connect: camera=%s, net_export=%s",
                self.camera_ip,
                self.net_export_ip,
            )
            return _build_direct_gige_device(self.camera_ip, self.net_export_ip)

        HikCamera._configure_enum_timeout(self._enum_timeout_ms)

        device_list = mv.MV_CC_DEVICE_INFO_LIST()
        ret = mv.MvCamera.MV_CC_EnumDevices(_DEVICE_LAYER_TYPES, device_list)
        if ret != 0:
            raise RuntimeError(f"EnumDevices failed: 0x{ret:x}")
        if device_list.nDeviceNum == 0:
            raise RuntimeError(
                "No camera found. Close MVS client and check connection.\n"
                + _connection_diagnostics()
            )

        if self.serial_number:
            for index in range(device_list.nDeviceNum):
                dev_info = ctypes.cast(
                    device_list.pDeviceInfo[index],
                    ctypes.POINTER(mv.MV_CC_DEVICE_INFO),
                ).contents
                devices = HikCamera._device_info_to_record(index, dev_info)
                if devices.serial_number == self.serial_number:
                    self.device_index = index
                    return dev_info
            raise ValueError(f"Camera with serial {self.serial_number!r} not found")

        assert self.device_index is not None
        if self.device_index >= device_list.nDeviceNum:
            raise IndexError(
                f"Device index {self.device_index} out of range "
                f"(found {device_list.nDeviceNum} camera(s))"
            )

        return ctypes.cast(
            device_list.pDeviceInfo[self.device_index],
            ctypes.POINTER(mv.MV_CC_DEVICE_INFO),
        ).contents

    def describe_connect_mode(self) -> str:
        if self._use_direct_ip:
            return f"direct GigE ({self.camera_ip} via {self.net_export_ip})"
        if self.serial_number:
            return f"serial {self.serial_number}"
        return f"enumerated index {self.device_index}"

    @staticmethod
    def _device_info_to_record(index: int, dev_info: mv.MV_CC_DEVICE_INFO) -> DeviceInfo:
        subnet_mask = None
        gateway = None
        net_export_ip = None
        host_ip = None
        user_defined_name = None

        if _is_gige_device(dev_info):
            transport = "GigE"
            gige_info = dev_info.SpecialInfo.stGigEInfo
            model_name = _decode_model_name(gige_info.chModelName)
            serial_number = _decode_serial_number(gige_info.chSerialNumber)
            ip_address = _decode_gige_ip(dev_info)
            subnet_mask = _decode_gige_ip_from_int(gige_info.nCurrentSubNetMask)
            gateway = _decode_gige_ip_from_int(gige_info.nDefultGateWay)
            net_export_ip = _decode_gige_ip_from_int(gige_info.nNetExport)
            host_ip = _decode_gige_ip_from_int(gige_info.nHostIP)
            user_defined_name = _decode_model_name(gige_info.chUserDefinedName) or None
        elif dev_info.nTLayerType == mv.MV_USB_DEVICE:
            transport = "USB3"
            model_name = _decode_model_name(dev_info.SpecialInfo.stUsb3VInfo.chModelName)
            serial_number = _decode_serial_number(
                dev_info.SpecialInfo.stUsb3VInfo.chSerialNumber
            )
            ip_address = None
        else:
            transport = "Unknown"
            model_name = "Unknown"
            serial_number = "Unknown"
            ip_address = None

        return DeviceInfo(
            index=index,
            model_name=model_name,
            serial_number=serial_number,
            transport=transport,
            ip_address=ip_address,
            subnet_mask=subnet_mask,
            gateway=gateway,
            net_export_ip=net_export_ip,
            host_ip=host_ip,
            user_defined_name=user_defined_name,
        )

    def trigger_software(self) -> None:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        if not self._software_trigger:
            raise RuntimeError("Camera is not in software trigger mode")
        ret = self._cam.MV_CC_SetCommandValue("TriggerSoftware")
        if ret != 0:
            raise RuntimeError(f"TriggerSoftware failed: 0x{ret:x}")

    def start_grabbing(self, warmup_frames: Optional[int] = None) -> None:
        if not self._opened:
            raise RuntimeError("Camera is not opened")
        if self._grabbing:
            return

        ret = self._cam.MV_CC_StartGrabbing()
        if ret != 0:
            raise RuntimeError(f"StartGrabbing failed: 0x{ret:x}")
        self._grabbing = True

        frames_to_discard = (
            self._gige_warmup_frames if warmup_frames is None else warmup_frames
        )
        for _ in range(max(frames_to_discard, 0)):
            self._discard_one_frame(timeout_ms=1000)

    def stop_grabbing(self) -> None:
        if not self._grabbing:
            return
        ret = self._cam.MV_CC_StopGrabbing()
        if ret != 0:
            logger.warning("StopGrabbing failed: 0x%x", ret)
        self._grabbing = False

    def _discard_one_frame(self, timeout_ms: int) -> None:
        st_out = mv.MV_FRAME_OUT()
        ctypes.memset(ctypes.byref(st_out), 0, ctypes.sizeof(st_out))
        ret = self._cam.MV_CC_GetImageBuffer(st_out, timeout_ms)
        if ret == 0:
            self._cam.MV_CC_FreeImageBuffer(st_out)

    def grab_bgr(
        self,
        timeout_ms: int = 5000,
        max_retries: int = 5,
        *,
        auto_start: bool = True,
    ) -> np.ndarray:
        return self.raw_to_bgr(
            self.grab_raw(
                timeout_ms=timeout_ms,
                max_retries=max_retries,
                auto_start=auto_start,
            )
        )

    def grab_raw(
        self,
        timeout_ms: int = 5000,
        max_retries: int = 5,
        *,
        auto_start: bool = True,
    ) -> RawFrame:
        if not self._grabbing:
            if not auto_start:
                raise RuntimeError("Camera is not grabbing")
            self.start_grabbing()

        last_error = 0
        for attempt in range(max_retries):
            st_out = mv.MV_FRAME_OUT()
            ctypes.memset(ctypes.byref(st_out), 0, ctypes.sizeof(st_out))

            ret = self._cam.MV_CC_GetImageBuffer(st_out, timeout_ms)
            if ret == mv.MV_E_ABNORMAL_IMAGE:
                last_error = ret
                self._cam.MV_CC_FreeImageBuffer(st_out)
                logger.warning(
                    "Corrupted frame discarded (attempt %d/%d): 0x%x",
                    attempt + 1,
                    max_retries,
                    ret,
                )
                continue
            if ret != 0:
                raise TimeoutError(f"GetImageBuffer failed: 0x{ret:x}")

            width = st_out.stFrameInfo.nWidth
            height = st_out.stFrameInfo.nHeight
            frame_len = st_out.stFrameInfo.nFrameLen
            pixel_type = st_out.stFrameInfo.enPixelType
            try:
                data = np.empty(frame_len, dtype=np.uint8)
                ctypes.memmove(data.ctypes.data, st_out.pBufAddr, frame_len)
                return RawFrame(
                    data=data,
                    width=width,
                    height=height,
                    pixel_type=pixel_type,
                )
            finally:
                free_ret = self._cam.MV_CC_FreeImageBuffer(st_out)
                if free_ret != 0:
                    logger.warning("FreeImageBuffer failed: 0x%x", free_ret)

        raise RuntimeError(
            f"GetImageBuffer failed after {max_retries} retries: 0x{last_error:x} "
            "(corrupted frames / packet loss)"
        )

    def raw_to_bgr(self, raw: RawFrame) -> np.ndarray:
        self._log_first_frame_format(
            pixel_type=raw.pixel_type,
            width=raw.width,
            height=raw.height,
            frame_len=raw.frame_len,
        )
        return self._raw_buffer_to_bgr(
            raw.data,
            raw.width,
            raw.height,
            raw.frame_len,
            raw.pixel_type,
        )

    def _log_first_frame_format(
        self,
        *,
        pixel_type: int,
        width: int,
        height: int,
        frame_len: int,
    ) -> None:
        if self._logged_first_frame_format:
            return
        self._logged_first_frame_format = True
        logger.info(
            "First frame pixel format: %s (0x%x), size=%dx%d, bytes=%d, BGR path: %s",
            describe_pixel_format(pixel_type),
            pixel_type,
            width,
            height,
            frame_len,
            describe_bgr_conversion(pixel_type),
        )

    def _raw_buffer_to_bgr(
        self,
        src_data: np.ndarray,
        width: int,
        height: int,
        frame_len: int,
        pixel_type: int,
    ) -> np.ndarray:
        src_buf = (ctypes.c_ubyte * frame_len).from_buffer_copy(src_data)

        if pixel_type == mv.PixelType_Gvsp_BGR8_Packed:
            return np.frombuffer(src_buf, dtype=np.uint8).reshape(height, width, 3).copy()

        if pixel_type == mv.PixelType_Gvsp_RGB8_Packed:
            rgb = np.frombuffer(src_buf, dtype=np.uint8).reshape(height, width, 3)
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

        if pixel_type == mv.PixelType_Gvsp_Mono8:
            gray = np.frombuffer(src_buf, dtype=np.uint8).reshape(height, width)
            return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

        if pixel_type in BAYER_TO_BGR:
            raw = np.frombuffer(src_buf, dtype=np.uint8).reshape(height, width)
            return cv2.cvtColor(raw, BAYER_TO_BGR[pixel_type])

        return self._convert_with_sdk(src_buf, width, height, frame_len, pixel_type)

    def _convert_with_sdk(
        self,
        src_buf,
        width: int,
        height: int,
        frame_len: int,
        pixel_type: int,
    ) -> np.ndarray:
        dst_size = width * height * 3
        dst_buf = (ctypes.c_ubyte * dst_size)()

        convert_param = mv.MV_CC_PIXEL_CONVERT_PARAM()
        ctypes.memset(ctypes.byref(convert_param), 0, ctypes.sizeof(convert_param))
        convert_param.nWidth = width
        convert_param.nHeight = height
        convert_param.pSrcData = ctypes.cast(src_buf, ctypes.POINTER(ctypes.c_ubyte))
        convert_param.nSrcDataLen = frame_len
        convert_param.enSrcPixelType = pixel_type
        convert_param.enDstPixelType = mv.PixelType_Gvsp_BGR8_Packed
        convert_param.pDstBuffer = ctypes.cast(dst_buf, ctypes.POINTER(ctypes.c_ubyte))
        convert_param.nDstBufferSize = dst_size

        ret = self._cam.MV_CC_ConvertPixelType(convert_param)
        if ret != 0:
            raise RuntimeError(f"ConvertPixelType failed: 0x{ret:x}")

        return np.frombuffer(dst_buf, dtype=np.uint8).reshape(height, width, 3).copy()

    def close(self) -> None:
        if self._grabbing:
            self.stop_grabbing()

        if self._opened:
            self._cam.MV_CC_CloseDevice()
            self._cam.MV_CC_DestroyHandle()
            self._opened = False
            self._logged_first_frame_format = False

        if self._sdk_acquired:
            release_sdk()
            self._sdk_acquired = False

    def __enter__(self) -> "HikCamera":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()
