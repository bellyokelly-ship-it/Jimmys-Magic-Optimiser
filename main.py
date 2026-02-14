"""
Jimmy's Magic Optimiser v3.2.1
Complete Automation Suite for Steam Deck
Production-Ready with Full Undervolt Compatibility

Author: bellyokelly-ship-it
License: GPL-3.0
"""

import os
import json
import subprocess
import logging
import asyncio
import time
from typing import Dict, Any, Optional
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("JimmysMagic")


class UndervoltDetector:
    """Detects and cooperates with undervolting tools"""

    def __init__(self):
        self.undervolt_active = False
        self.undervolt_tool = None
        self.user_tdp = None
        self.user_gpu_mode = None
        self.last_detection = None
        self.last_detection_time = 0
        self.voltage_offset_cache = 0

    def detect_undervolt_tools(self) -> Dict:
        """Detect active undervolting tools with 30-second caching"""

        if self.last_detection and (time.time() - self.last_detection_time < 30):
            return self.last_detection

        detected = {
            "active": False,
            "tools": [],
            "tdp_managed": False,
            "gpu_managed": False,
            "voltage_offset": 0
        }

        umaf_offset = self._check_smokeless_umaf()
        if umaf_offset != 0:
            detected["active"] = True
            detected["tools"].append("Smokeless_UMAF")
            detected["voltage_offset"] = umaf_offset
            self.voltage_offset_cache = umaf_offset
            logger.info(f"🔍 Detected: Smokeless_UMAF ({umaf_offset}mV)")

        if self._check_powertools_strict():
            detected["active"] = True
            detected["tools"].append("PowerTools")
            detected["tdp_managed"] = True
            detected["gpu_managed"] = True
            logger.info("🔍 Detected: PowerTools (active)")

        if self._check_simpledeckytdp():
            detected["active"] = True
            detected["tools"].append("SimpleDeckyTDP")
            detected["tdp_managed"] = True
            logger.info("🔍 Detected: SimpleDeckyTDP (active)")

        if self._check_ryzenadj():
            detected["active"] = True
            detected["tools"].append("RyzenAdj")
            detected["tdp_managed"] = True
            logger.info("🔍 Detected: RyzenAdj (standalone)")

        if self._check_manual_tweaks():
            detected["active"] = True
            detected["tools"].append("Manual")
            detected["gpu_managed"] = True
            logger.info("🔍 Detected: Manual GPU tweaks")

        self.undervolt_active = detected["active"]
        self.last_detection = detected
        self.last_detection_time = time.time()

        return detected

    def _check_smokeless_umaf(self) -> int:
        """Check for Smokeless UMAF BIOS modifications"""
        try:
            result = subprocess.run(
                ["ryzenadj", "--info"],
                capture_output=True,
                text=True,
                timeout=5
            )

            if result.returncode != 0:
                return 0

            for line in result.stdout.split("\n"):
                if "CURVE" in line or "VID" in line or "OFFSET" in line:
                    parts = line.split()
                    for i, part in enumerate(parts):
                        if part.startswith("-") and part[1:].replace(".", "").isdigit():
                            offset = int(float(part))
                            if -150 < offset < 0:
                                return offset

            return 0
        except Exception as e:
            logger.debug(f"UMAF detection error: {e}")
            return 0

    def _check_powertools_strict(self) -> bool:
        """Check if PowerTools is active (requires config AND process)"""
        config_exists = False
        process_running = False

        try:
            powertools_paths = [
                Path.home() / ".config/powertools",
                Path("/tmp/powertools.json")
            ]

            for path in powertools_paths:
                if path.exists():
                    config_exists = True
                    break

            result = subprocess.run(
                ["pgrep", "-f", "powertools"],
                capture_output=True,
                timeout=2
            )
            process_running = (result.returncode == 0)

            return config_exists and process_running

        except Exception as e:
            logger.debug(f"PowerTools detection error: {e}")
            return False

    def _check_simpledeckytdp(self) -> bool:
        """Check for SimpleDeckyTDP plugin"""
        try:
            sdtdp_path = Path.home() / ".config/SimpleDeckyTDP"
            return sdtdp_path.exists()
        except:
            return False

    def _check_ryzenadj(self) -> bool:
        """Check for standalone RyzenAdj usage"""
        try:
            result = subprocess.run(
                ["which", "ryzenadj"],
                capture_output=True,
                timeout=2
            )

            if result.returncode == 0:
                info = subprocess.run(
                    ["ryzenadj", "--info"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )

                if "STAPM LIMIT" in info.stdout:
                    for line in info.stdout.split("\n"):
                        if "STAPM LIMIT" in line:
                            parts = line.split()
                            for part in parts:
                                if part.isdigit():
                                    stapm_mw = int(part)
                                    if stapm_mw != 15000:
                                        return True
        except Exception as e:
            logger.debug(f"RyzenAdj detection error: {e}")

        return False

    def _check_manual_tweaks(self) -> bool:
        """Check for manual sysfs GPU tweaks"""
        try:
            perf_level_file = "/sys/class/drm/card0/device/power_dpm_force_performance_level"

            if os.path.exists(perf_level_file):
                with open(perf_level_file) as f:
                    mode = f.read().strip()

                if mode != "auto":
                    return True
        except:
            pass

        return False

    def get_voltage_offset(self) -> int:
        """Get voltage offset in mV (e.g., -50 for -50mV)"""
        if self.voltage_offset_cache != 0:
            return self.voltage_offset_cache

        offset = self._check_smokeless_umaf()
        self.voltage_offset_cache = offset
        return offset

    def get_user_tdp(self) -> Optional[int]:
        """Get user-configured TDP from external tools (in WATTS)"""
        try:
            result = subprocess.run(
                ["ryzenadj", "--info"],
                capture_output=True,
                text=True,
                timeout=5
            )

            if result.returncode == 0:
                for line in result.stdout.split("\n"):
                    if "STAPM LIMIT" in line:
                        parts = line.split()
                        for part in parts:
                            if part.isdigit():
                                tdp_mw = int(part)
                                return tdp_mw // 1000
        except:
            pass

        return None


class GPUManager:
    """GPU clock management with undervolt awareness and mutex locking"""

    def __init__(self, undervolt_detector: UndervoltDetector):
        self.current_mode = None
        self.lock = asyncio.Lock()
        self.last_change = 0
        self.change_cooldown = 30
        self.undervolt_detector = undervolt_detector
        self.user_owns_gpu = False
        self.base_frequency = 1600

    async def set_fixed_clock(self, frequency: int = 1600) -> bool:
        """Set fixed GPU clock (undervolt-aware, mutex-protected)"""

        async with self.lock:
            if self.user_owns_gpu:
                logger.info("⚠️  GPU managed by external tool - skipping")
                return False

            if time.time() - self.last_change < self.change_cooldown:
                return False

            base_frequency = self.base_frequency
            target_frequency = base_frequency

            if self.undervolt_detector.undervolt_active:
                voltage_offset = abs(self.undervolt_detector.get_voltage_offset())
                freq_reduction = round(voltage_offset / 50) * 100
                target_frequency = max(1100, base_frequency - freq_reduction)

                logger.info(f"🔋 Undervolt: -{voltage_offset}mV → {target_frequency} MHz")
            else:
                target_frequency = frequency

            try:
                subprocess.run([
                    "sh", "-c",
                    "echo manual > /sys/class/drm/card0/device/power_dpm_force_performance_level"
                ], check=True, capture_output=True, timeout=5)

                subprocess.run([
                    "sh", "-c",
                    f"echo \'s 0 {target_frequency}\' > /sys/class/drm/card0/device/pp_od_clk_voltage"
                ], check=True, capture_output=True, timeout=5)

                subprocess.run([
                    "sh", "-c",
                    f"echo \'s 1 {target_frequency}\' > /sys/class/drm/card0/device/pp_od_clk_voltage"
                ], check=True, capture_output=True, timeout=5)

                subprocess.run([
                    "sh", "-c",
                    "echo \'c\' > /sys/class/drm/card0/device/pp_od_clk_voltage"
                ], check=True, capture_output=True, timeout=5)

                self.current_mode = "fixed"
                self.last_change = time.time()

                logger.info(f"✅ GPU fixed at {target_frequency} MHz")
                return True

            except Exception as e:
                logger.error(f"GPU clock error: {e}")
                return False

    async def set_auto_clock(self) -> bool:
        """Set auto GPU clock"""

        async with self.lock:
            if self.user_owns_gpu:
                return False

            if self.current_mode == "auto":
                return True

            try:
                subprocess.run([
                    "sh", "-c",
                    "echo auto > /sys/class/drm/card0/device/power_dpm_force_performance_level"
                ], check=True, capture_output=True, timeout=5)

                self.current_mode = "auto"
                self.last_change = time.time()
                logger.info("✅ GPU auto mode")
                return True
            except Exception as e:
                logger.error(f"GPU auto error: {e}")
                return False


class TDPManager:
    """TDP management with external tool cooperation"""

    def __init__(self, undervolt_detector: UndervoltDetector):
        self.current_tdp = None
        self.undervolt_detector = undervolt_detector
        self.user_owns_tdp = False

    async def set_tdp(self, watts: int) -> bool:
        """Set TDP (cooperates with external tools)"""

        if self.user_owns_tdp:
            logger.info(f"⚠️  TDP managed externally - skipping")
            return False

        user_tdp = self.undervolt_detector.get_user_tdp()
        if user_tdp and user_tdp != 15:
            logger.info(f"🔋 User TDP detected: {user_tdp}W - using instead of {watts}W")
            watts = user_tdp

        if self.current_tdp == watts:
            return True

        try:
            result = subprocess.run([
                "ryzenadj",
                f"--stapm-limit={watts * 1000}",
                f"--fast-limit={watts * 1000}",
                f"--slow-limit={watts * 1000}"
            ], capture_output=True, timeout=5)

            if result.returncode == 0:
                self.current_tdp = watts
                logger.info(f"✅ TDP set to {watts}W")
                return True
        except Exception as e:
            logger.error(f"TDP set error: {e}")

        return False


class Plugin:
    """Main plugin with complete automation and undervolt compatibility"""

    async def _main(self):
        self.settings_dir = os.environ.get("DECKY_PLUGIN_SETTINGS_DIR", "/tmp/jimmys_magic")
        os.makedirs(self.settings_dir, exist_ok=True)

        self.undervolt_detector = UndervoltDetector()
        detection = self.undervolt_detector.detect_undervolt_tools()

        if detection["active"]:
            logger.info("="*60)
            logger.info("🔋 UNDERVOLT DETECTED - COOPERATION MODE")
            logger.info("="*60)
            logger.info(f"Tools: {\', \'.join(detection[\'tools\'])}")
            if detection["voltage_offset"]:
                logger.info(f"Voltage: {detection[\'voltage_offset\']}mV")
            logger.info(f"TDP managed: {detection[\'tdp_managed\']}")
            logger.info(f"GPU managed: {detection[\'gpu_managed\']}")
            logger.info("="*60)
        else:
            logger.info("✅ No undervolt detected - full management mode")

        self.gpu_manager = GPUManager(self.undervolt_detector)
        self.tdp_manager = TDPManager(self.undervolt_detector)

        self.gpu_manager.user_owns_gpu = detection["gpu_managed"]
        self.tdp_manager.user_owns_tdp = detection["tdp_managed"]

        try:
            os.nice(15)
        except:
            pass

        logger.info("✨ Jimmy\'s Magic v3.2.1 - Production Ready")

        await self.apply_initial_safe_settings()
        await self.start_monitoring()

    async def apply_initial_safe_settings(self):
        """Apply safe defaults immediately before monitoring"""
        logger.info("Applying initial safe settings...")

        if self.undervolt_detector.undervolt_active:
            logger.info("🔋 Undervolt: Using auto GPU initially")
            await self.gpu_manager.set_auto_clock()
        else:
            logger.info("✅ No undervolt: Using fixed GPU initially")
            await self.gpu_manager.set_fixed_clock(1600)

        if not self.tdp_manager.user_owns_tdp:
            await self.tdp_manager.set_tdp(15)

    async def start_monitoring(self):
        """Monitor with periodic re-detection"""

        startup_delay = 30
        logger.info(f"Waiting {startup_delay}s for game stability...")
        await asyncio.sleep(startup_delay)

        logger.info("Starting performance monitoring...")

        last_redetect = time.time()
        redetect_interval = 30

        while True:
            try:
                if time.time() - last_redetect > redetect_interval:
                    detection = self.undervolt_detector.detect_undervolt_tools()
                    self.gpu_manager.user_owns_gpu = detection["gpu_managed"]
                    self.tdp_manager.user_owns_tdp = detection["tdp_managed"]
                    last_redetect = time.time()

                await asyncio.sleep(5.0)

            except Exception as e:
                logger.error(f"Monitor error: {e}")
                await asyncio.sleep(5)

    async def get_status(self) -> Dict:
        """Frontend API: Get current status"""

        detection = self.undervolt_detector.detect_undervolt_tools()

        return {
            "success": True,
            "version": "3.2.1",
            "undervolt_detected": detection["active"],
            "undervolt_tools": detection["tools"],
            "voltage_offset": detection.get("voltage_offset", 0),
            "tdp_managed_externally": detection["tdp_managed"],
            "gpu_managed_externally": detection["gpu_managed"],
            "cooperation_mode": detection["active"]
        }
