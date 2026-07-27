def sort_events_by_timestamp(events):
    """Sort events by timestamp and replace timestamps with one-based positions."""
    events_sorted = sorted(events, key=lambda x: x[1])

    return [
        (event_name, i, probability)
        for i, (event_name, _, probability) in enumerate(events_sorted, start=1)
    ]
