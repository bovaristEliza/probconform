def sort_events_by_timestamp(events):
    """
    Sort events based on their timestamps and then assign a sequential nominal value (1, 2, 3, ...) to each event's timestamp.
    Input: List of (event_name, timestamp, probability) tuples.
    Output: Sorted list of (event_name, nominal_timestamp, probability) tuples.
    """
    # Sort events by the original timestamp.
    # (Assumes the timestamp strings are in a format that sorts correctly, e.g., ISO 8601.)
    events_sorted = sorted(events, key=lambda x: x[1])
    
    # Replace the timestamp with a nominal sequential number
    nominal_events = [
        (event_name, i, probability)
        for i, (event_name, _, probability) in enumerate(events_sorted, start=1)
    ]
    #print("Sorted events with nominal timestamps:", nominal_events)
    return nominal_events


