"""Time-weighted return: how the investments did, ignoring when money was added."""


def twr_index(days):
    """days: (value, flow) pairs in date order, where flow is money added (or taken out) that day.

    Returns growth of 1.0 for each day. A flow counts from the start of its day, so a
    deposit raises the starting value instead of looking like a gain.
    """
    index, previous, out = 1.0, 0, []
    for value, flow in days:
        start = previous + flow
        if start > 0:
            index *= value / start
        out.append(index)
        previous = value
    return out
