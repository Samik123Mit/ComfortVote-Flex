"""Weather and sun for the simulated clinic.

SOURCED: monthly mean daily max/min temperature and 17:30 IST relative humidity, 1991-2020 normals as tabulated on
Wikipedia (Climate of Delhi, Jaipur, Climate of Mumbai, Bengaluru, Shimla; retrieved Dec 2026; the Delhi and Mumbai
tables cite IMD, the Bengaluru temperatures cite NOAA/Tokyo Climate Center).
SYNTHETIC: everything between those numbers. The hour-by-hour profile is a smooth curve, not a measured day.
Sun position is astronomical (Cooper declination, Spencer equation of time). Irradiance is a clear-sky estimate
(Haurwitz) cut by an assumed cloud factor, so it is indicative, not a forecast.
"""
import math

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
SEASON = range(2, 10)               # March to October, the 8 cooling months used throughout
MID_DAY = [17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344]


def _city(name, zone, lat, lon, tmax, tmin, rh):
    return dict(name=name, zone=zone, lat=lat, lon=lon, tmax=tmax, tmin=tmin, rh=rh)


CITIES = {
    "delhi": _city("Delhi", "Composite", 28.58, 77.21,
                   [20.1, 24.2, 29.9, 36.5, 39.9, 39.0, 35.6, 34.2, 34.1, 33.0, 28.4, 22.8],
                   [7.5, 10.6, 15.6, 21.3, 25.8, 27.7, 27.5, 26.7, 25.0, 19.5, 13.0, 8.4],
                   [57, 46, 37, 25, 28, 43, 63, 68, 60, 47, 52, 59]),
    "jaipur": _city("Jaipur", "Hot and dry", 26.82, 75.80,
                    [22.5, 26.1, 32.0, 37.6, 41.1, 39.7, 34.8, 32.7, 34.2, 34.1, 29.6, 25.1],
                    [8.4, 12.0, 17.4, 22.8, 27.1, 27.9, 26.2, 24.9, 24.0, 20.1, 14.4, 9.9],
                    [38, 31, 22, 18, 19, 35, 62, 69, 52, 32, 34, 39]),
    "mumbai": _city("Mumbai", "Warm and humid", 19.09, 72.86,
                    [31.2, 31.7, 32.7, 33.3, 34.3, 34.8, 29.4, 29.0, 30.9, 34.9, 34.5, 32.3],
                    [19.8, 23.2, 23.4, 25.6, 29.3, 29.5, 27.7, 27.3, 27.1, 27.7, 26.2, 24.0],
                    [49, 47, 51, 59, 65, 74, 81, 81, 76, 63, 56, 51]),
    "bengaluru": _city("Bengaluru", "Temperate", 12.97, 77.59,
                       [28.4, 30.9, 33.4, 34.1, 33.1, 29.7, 28.3, 28.1, 28.6, 28.5, 27.4, 26.9],
                       [16.1, 17.6, 20.2, 22.1, 21.8, 20.6, 20.1, 20.0, 20.0, 19.8, 18.3, 16.4],
                       [41, 32, 29, 35, 47, 62, 65, 67, 64, 65, 61, 53]),
    "shimla": _city("Shimla", "Cold", 31.10, 77.17,
                    [9.3, 10.3, 14.5, 19.8, 23.0, 23.8, 21.3, 20.5, 20.4, 18.9, 15.4, 11.9],
                    [1.7, 2.4, 6.1, 10.8, 13.6, 15.1, 14.6, 14.2, 12.9, 10.5, 7.0, 4.0],
                    [65, 64, 57, 48, 49, 65, 86, 88, 79, 62, 63, 61]),
}
GROUND_REFLECTANCE = 0.2


def daily_curve(tmin, tmax, hour):
    """Smooth day: minimum about 05:00, maximum about 15:00."""
    phase = (hour - 5) / 10 if hour <= 15 else 1 + (hour - 15) / 14
    return (tmin + tmax) / 2 - (tmax - tmin) / 2 * math.cos(math.pi * phase)


class Weather:
    """One representative day of a month. d_temp / d_rh / solar are the Scenario Lab's offsets."""

    def __init__(self, city="delhi", month=4, d_temp=0.0, d_rh=0.0, solar=1.0):
        self.city_id, self.month = city, month
        self.c = CITIES[city]
        self.d_temp, self.d_rh, self.solar = d_temp, d_rh, solar
        self.doy = MID_DAY[month]
        self.running_mean = (self.c["tmax"][month] + self.c["tmin"][month]) / 2 + d_temp

    def temp(self, hour):
        return daily_curve(self.c["tmin"][self.month], self.c["tmax"][self.month], hour) + self.d_temp

    def rh(self, hour):
        """17:30 normal, raised in cooler hours as if the air's moisture stayed roughly constant."""
        ref = daily_curve(self.c["tmin"][self.month], self.c["tmax"][self.month], 17.5) + self.d_temp
        return min(95.0, max(10.0, self.c["rh"][self.month] * math.exp(-0.055 * (self.temp(hour) - ref)) + self.d_rh))

    def sun(self, hour):
        """(altitude, azimuth from north) in degrees at a clock hour in IST."""
        b = 2 * math.pi * (self.doy - 1) / 365
        eot = 229.18 * (0.000075 + 0.001868 * math.cos(b) - 0.032077 * math.sin(b)
                        - 0.014615 * math.cos(2 * b) - 0.04089 * math.sin(2 * b))       # minutes
        solar_hour = hour + (4 * (self.c["lon"] - 82.5) + eot) / 60
        dec = math.radians(23.45 * math.sin(2 * math.pi * (284 + self.doy) / 365))
        lat, h = math.radians(self.c["lat"]), math.radians(15 * (solar_hour - 12))
        sin_alt = math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(h)
        az = math.atan2(math.sin(h), math.cos(h) * math.sin(lat) - math.tan(dec) * math.cos(lat))
        return math.degrees(math.asin(sin_alt)), (math.degrees(az) + 180) % 360

    def irradiance(self, hour):
        """(global horizontal, direct normal, diffuse horizontal) in W/m2."""
        cz = math.sin(math.radians(self.sun(hour)[0]))
        if cz <= 0.02:
            return 0.0, 0.0, 0.0
        clear = 1098 * cz * math.exp(-0.057 / cz)
        cloud = min(0.6, max(0.0, (self.c["rh"][self.month] - 45) / 60))     # assumption: humid months are cloudier
        ghi = clear * (1 - 0.75 * cloud) * self.solar
        share = 0.18 + 0.75 * cloud                                          # diffuse share, assumption
        return ghi, min(950.0, ghi * (1 - share) / cz), ghi * share

    def on_window(self, hour, azimuth):
        """Sunlight on a vertical window facing `azimuth` degrees from north, W/m2."""
        ghi, dni, dhi = self.irradiance(hour)
        if not ghi:
            return 0.0
        alt, az = self.sun(hour)
        cos_i = math.cos(math.radians(alt)) * math.cos(math.radians(az - azimuth))
        return dni * max(0.0, cos_i) + dhi * 0.5 + ghi * GROUND_REFLECTANCE * 0.5
