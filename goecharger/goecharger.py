# -*- coding: utf-8 -*-

# API-documentation: https://go-e.co/app/api.pdf

import requests
from enum import Enum
from json.decoder import JSONDecodeError


class GoeChargerStatusMapper:

    def __phaseDetection(self, phase, bit):
        if phase & bit:
            return 'on'
        else:
            return 'off'

    def mapApiStatusResponse(self, status):
        car_status = GoeCharger.GO_CAR_STATUS.get(status.get('car')) or 'unknown'
        charger_max_current = int(status.get('amp', 0))
        charger_absolute_max_current = int(status.get('ama', 0))
        charger_err = GoeCharger.GO_ERR.get(status.get('err')) or 'UNKNOWN'
        charger_access = GoeCharger.GO_ACCESS.get(status.get('ast')) or 'unknown'
        allow_charging = GoeCharger.GO_ALLOW_CHARGING.get(status.get('alw')) or 'unknown'
        stop_mode = GoeCharger.GO_STOP_MODE.get(status.get('stp')) or 'unknown'
        cable_max_current = int(status.get('cbl', 0))
        cable_lock_mode = int(status.get('ust', 0))

        def valueOrNull(array, index):
            try:
                return array[index]
            except IndexError:
                return 0

        def nrgValue(index, divisor=1):
            # Older firmwares send integers, newer ones (e.g. 060.x) floats
            # such as 234.6699982. Keep the fractional part instead of
            # truncating it, but return exactly the same values as before
            # for integer input.
            value = float(valueOrNull(status.get('nrg', []), index)) / divisor
            if divisor == 1 and value.is_integer():
                return int(value)
            return round(value, 3)

        try:
            phase = int(status.get('pha'))

            pre_contactor_l3 = self.__phaseDetection(phase, 0x20)
            pre_contactor_l2 = self.__phaseDetection(phase, 0x10)
            pre_contactor_l1 = self.__phaseDetection(phase, 0x08)
            post_contactor_l3 = self.__phaseDetection(phase, 0x04)
            post_contactor_l2 = self.__phaseDetection(phase, 0x02)
            post_contactor_l1 = self.__phaseDetection(phase, 0x01)
        except Exception:
            pre_contactor_l1 = pre_contactor_l2 = pre_contactor_l3 = 'unknown'
            post_contactor_l1 = post_contactor_l2 = post_contactor_l3 = 'unknown'

        if len(status.get('tma', [])) > 0:
            # A sensor can send null: it is unknown and not part of the mean.
            temps = [valueOrNull(status.get('tma', []), index)
                     for index in (GoeCharger.TMA_0, GoeCharger.TMA_1, GoeCharger.TMA_2, GoeCharger.TMA_3)]
            charger_temps = [None if t is None else round(float(t), 2) for t in temps]
            known = [float(t) for t in temps if t is not None]
            if all(t is None for t in status.get('tma', [])[:4]):
                charger_temp = None
            else:
                charger_temp = round(int(sum(known) / len(known)), 2)
        elif status and 'tmp' not in status:
            # Some firmwares (e.g. 060.x on hardware v3) report no temperature
            # via API v1 at all: report it as unknown instead of 0 degrees.
            charger_temp = None
            charger_temps = [None] * 4
        else:
            charger_temp = int(status.get('tmp', 0))  # Deprecated: Just for chargers with old firmware
            # Old firmwares only send 'tmp'; no per-sensor values are known.
            # An empty status (charger not reachable) keeps the previous 0 values.
            charger_temps = [None] * 4 if status else [0.0] * 4

        current_session_charged_energy = round(int(status.get('dws', 0)) / 360000.0, 5)
        charge_limit = int(status.get('dwo', 0)) / 10.0
        adapter = GoeCharger.GO_ADAPTER.get(status.get('adi')) or 'unknown'
        unlocked_by_card = int(status.get('uby', 0))
        energy_total = int(status.get('eto', 0)) / 10.0
        energy_by_token = {
                'token_a': int(status.get('eca', 0)) / 10,
                'token_r': int(status.get('ecr', 0)) / 10,
                'token_d': int(status.get('ecd', 0)) / 10,
                'token_4': int(status.get('ec4', 0)) / 10,
                'token_5': int(status.get('ec5', 0)) / 10,
                'token_6': int(status.get('ec6', 0)) / 10,
                'token_7': int(status.get('ec7', 0)) / 10,
                'token_8': int(status.get('ec8', 0)) / 10,
                'token_9': int(status.get('ec9', 0)) / 10,
                'token_1': int(status.get('ec1', 0)) / 10
        }
        wifi = 'connected' if status.get('wst') == '3' else 'unknown' if status.get('wst') is None else 'not connected'
        firmware = status.get('fwv', 'unknown')
        serial_number = status.get('sse', 'unknown')
        wifi_ssid = status.get('wss', 'unknown')
        wifi_enabled = 'on' if status.get('wen') == '1' else 'off' if status.get('wen') == '0' else 'unknown'
        timezone_offset = int(status.get('tof', 0)) - 100
        timezone_dst_offset = int(status.get('tds', 0))

        return ({
            'car_status': car_status,
            'charger_max_current': charger_max_current,
            'charger_absolute_max_current': charger_absolute_max_current,
            'charger_err': charger_err,
            'charger_access': charger_access,
            'allow_charging': allow_charging,
            'stop_mode': stop_mode,
            'cable_lock_mode': cable_lock_mode,
            'cable_max_current': cable_max_current,
            'pre_contactor_l1': pre_contactor_l1,
            'pre_contactor_l2': pre_contactor_l2,
            'pre_contactor_l3': pre_contactor_l3,
            'post_contactor_l1': post_contactor_l1,
            'post_contactor_l2': post_contactor_l2,
            'post_contactor_l3': post_contactor_l3,
            'charger_temp': charger_temp,  # Deprecated: Just for chargers with old firmware
            'charger_temp0': charger_temps[0],
            'charger_temp1': charger_temps[1],
            'charger_temp2': charger_temps[2],
            'charger_temp3': charger_temps[3],
            'current_session_charged_energy': round(current_session_charged_energy, 5),
            'charge_limit': charge_limit,
            'adapter': adapter,
            'unlocked_by_card': unlocked_by_card,
            'energy_total': energy_total,
            'energy_by_token': energy_by_token,
            'wifi': wifi,

            'u_l1': nrgValue(GoeCharger.U_L1),
            'u_l2': nrgValue(GoeCharger.U_L2),
            'u_l3': nrgValue(GoeCharger.U_L3),
            'u_n': nrgValue(GoeCharger.U_N),
            'i_l1': nrgValue(GoeCharger.I_L1, 10.0),
            'i_l2': nrgValue(GoeCharger.I_L2, 10.0),
            'i_l3': nrgValue(GoeCharger.I_L3, 10.0),
            'p_l1': nrgValue(GoeCharger.P_L1, 10.0),
            'p_l2': nrgValue(GoeCharger.P_L2, 10.0),
            'p_l3': nrgValue(GoeCharger.P_L3, 10.0),
            'p_n': nrgValue(GoeCharger.P_N, 10.0),
            'p_all': nrgValue(GoeCharger.P_ALL, 100.0),
            'lf_l1': nrgValue(GoeCharger.LF_L1),
            'lf_l2': nrgValue(GoeCharger.LF_L2),
            'lf_l3': nrgValue(GoeCharger.LF_L3),
            'lf_n': nrgValue(GoeCharger.LF_N),

            'firmware': firmware,
            'serial_number': serial_number,
            'wifi_ssid': wifi_ssid,
            'wifi_enabled': wifi_enabled,
            'timezone_offset': timezone_offset,
            'timezone_dst_offset': timezone_dst_offset

        })


class GoeCharger:
    host = ''

    def __init__(self, host):
        if (host is None or host == ''):
            raise ValueError("host must be specified")
        self.host = host

    GO_CAR_STATUS = {
        '1': 'Charger ready, no vehicle',
        '2': 'charging',
        '3': 'Waiting for vehicle',
        '4': 'charging finished, vehicle still connected'
    }

    GO_ADAPTER = {
        '0': 'No Adapter',
        '1': '16A-Adapter'
    }

    class AccessType(Enum):
        FREE = 0
        RFID_APP = 1
        AUTO = 2

    class CableLockMode(Enum):
        UNLOCKCARFIRST = 0
        AUTOMATIC = 1
        LOCKED = 2

    U_L1 = 0
    U_L2 = 1
    U_L3 = 2
    U_N = 3
    I_L1 = 4
    I_L2 = 5
    I_L3 = 6
    P_L1 = 7
    P_L2 = 8
    P_L3 = 9
    P_N = 10
    P_ALL = 11
    LF_L1 = 12
    LF_L2 = 13
    LF_L3 = 14
    LF_N = 15

    TMA_0 = 0
    TMA_1 = 1
    TMA_2 = 2
    TMA_3 = 3

    GO_ERR = {
        '0': 'OK',
        '1': 'RCCB',
        '3': 'PHASE',
        '8': 'NO_GROUND',
        '10': 'INTERNAL'
    }

    GO_ACCESS = {
        '0': 'free',
        '1': 'rfid/app',
        '2': 'cost based / automatic'
    }

    GO_ALLOW_CHARGING = {
        '0': 'off',
        '1': 'on'
    }
    GO_STOP_MODE = {
        '0': 'manual',
        '2': 'kWh based'
    }

    def __queryStatusApi(self):
        try:
            statusRequest = requests.get("http://%s/status" % self.host, timeout=5)  # TODO: Configurable Timeout
            status = statusRequest.json()
            return status
        except (requests.exceptions.ConnectTimeout, requests.exceptions.ConnectionError):
            return {}

    def __setParameter(self, parameter, value):
        setRequest = requests.get("http://%s/mqtt?payload=%s=%s" % (self.host, parameter, value))
        return GoeChargerStatusMapper().mapApiStatusResponse(setRequest.json())

    def setAccessType(self, accessType):
        if (
            accessType == GoeCharger.AccessType.FREE or
            accessType == GoeCharger.AccessType.RFID_APP or
            accessType == GoeCharger.AccessType.AUTO
        ):
            return self.__setParameter('ast', str(accessType.value))

        raise ValueError('Invalid AccessType: %d provided' % accessType)

    def setCableLockMode(self, cableCableLockMode):
        if (
            cableCableLockMode == GoeCharger.CableLockMode.UNLOCKCARFIRST or
            cableCableLockMode == GoeCharger.CableLockMode.AUTOMATIC or
            cableCableLockMode == GoeCharger.CableLockMode.LOCKED
        ):
            return self.__setParameter('ust', str(cableCableLockMode.value))

        raise ValueError('Invalid CableLockMode: %d provided' % cableCableLockMode)

    def setAllowCharging(self, allow):
        if allow:
            return self.__setParameter('alw', '1')
        else:
            return self.__setParameter('alw', '0')

    # TODO: not necessary (tested with fw 033)
    def setAutoStop(self, autoStop):
        if autoStop:
            return self.__setParameter('stp', '2')
        else:
            return self.__setParameter('stp', '0')

    def setStandbyColor(self, color):
        color = color & 0xFFFFFF
        return self.__setParameter('cid', str(color))

    def setChargingActiveColor(self, color):
        color = color & 0xFFFFFF
        return self.__setParameter('cch', str(color))

    def setChargingFinishedColor(self, color):
        color = color & 0xFFFFFF
        return self.__setParameter('cfi', str(color))

    def setLedBrightness(self, brightness):
        if brightness < 0:
            brightness = 0
        if brightness > 255:
            brightness = 255
        return self.__setParameter('lbr', str(brightness))

    def setLedAutoTurnOff(self, autoTurnOff):
        if autoTurnOff:
            return self.__setParameter('r2x', '1')
        else:
            return self.__setParameter('r2x', '0')

    def setAbsoluteMaxCurrent(self, maxCurrent):
        if maxCurrent < 6:
            maxCurrent = 6
        if maxCurrent > 32:
            maxCurrent = 32
        return self.__setParameter('ama', str(maxCurrent))

    def setMaxCurrent(self, current):
        if current < 6:
            current = 6
        if current > 32:
            current = 32
        return self.__setParameter('amp', str(current))

    def setTmpMaxCurrent(self, current):
        if current < 6:
            current = 6
        if current > 32:
            current = 32
        return self.__setParameter('amx', str(current))

    def setChargeLimit(self, chargeLimit):
        limit = int(chargeLimit * 10) if chargeLimit >= 0 else 0
        return self.__setParameter('dwo', str(limit))

    def setButtonCurrentValue(self, step, current):
        if step < 1 or step > 5:
            raise ValueError('Invalid Button step %d requested!' % step)
        if current < 6:
            current = 0
        if current > 32:
            current = 32
        return self.__setParameter('al%d' % step, str(current))

    def requestStatus(self):
        response = {}
        try:
            status = self.__queryStatusApi()
            response = GoeChargerStatusMapper().mapApiStatusResponse(status)
        except JSONDecodeError:
            response = GoeChargerStatusMapper().mapApiStatusResponse({})
        return response
