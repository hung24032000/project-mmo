import datetime

from server.time_settings import get_utc_offset


def utc_now():
    """Return the project's canonical "now": NAIVE local time at the UTC offset
    configured in data/time_settings.json (default UTC+7).

    Despite the historical name this is not true UTC. All database timestamp
    columns are `timestamp WITHOUT time zone` and store this same local naive
    convention, so never mix values from this function with aware datetimes,
    datetime.utcnow(), or epoch conversions like datetime.utcfromtimestamp().
    """
    local_tz = datetime.timezone(datetime.timedelta(hours=get_utc_offset()))
    return datetime.datetime.now(local_tz).replace(tzinfo=None)
