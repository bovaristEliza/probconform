import xml.etree.ElementTree as ET
from xml.sax.saxutils import quoteattr
from trace_utils import sort_events_by_timestamp


def _namespace_uri(element):
    if element.tag.startswith("{"):
        return element.tag[1:].split("}", maxsplit=1)[0]
    return ""


def _qualified_tag(tag, namespace_uri):
    if namespace_uri:
        return f"{{{namespace_uri}}}{tag}"
    return tag


# Function to parse the .xes/xml file and return the traces.
def parse_xes(file_path, activity_key="concept:name", max_traces=None):
    # List to hold all traces.
    traces = []
    namespace_uri = None
    # Qualified tags, resolved once the document namespace is known. Each event's
    # attributes are then read in a single pass over its children, dispatching on
    # tag + key, instead of issuing ~3 XPath `.find([@key=...])` lookups per event.
    # On BPI logs (~850k events) the per-event XPath evaluation dominated parsing.
    trace_tag = event_tag = string_tag = date_tag = None

    context = ET.iterparse(file_path, events=("start", "end"))
    try:
        for event_type, element in context:
            if namespace_uri is None and event_type == "start":
                namespace_uri = _namespace_uri(element)
                trace_tag = _qualified_tag("trace", namespace_uri)
                event_tag = _qualified_tag("event", namespace_uri)
                string_tag = _qualified_tag("string", namespace_uri)
                date_tag = _qualified_tag("date", namespace_uri)

            if event_type != "end" or element.tag != trace_tag:
                continue

            event_list = []

            # Collect all events.
            for event in element.iterfind(event_tag):
                event_name = None
                fallback_name = None
                timestamp = None
                probability = 1.0

                for child in event:
                    tag = child.tag
                    if tag == string_tag:
                        key = child.get("key")
                        if key == activity_key:
                            event_name = child.get("value")
                        elif key == "concept:name":
                            fallback_name = child.get("value")
                        elif key == "prob":
                            probability = float(child.get("value"))
                    elif tag == date_tag and child.get("key") == "time:timestamp":
                        timestamp = child.get("value")

                if event_name is None:
                    event_name = fallback_name
                if event_name is None:
                    raise ValueError(f"Event has no '{activity_key}' or 'concept:name' attribute")

                event_list.append((event_name, timestamp, probability))

            # Sort events by timestamp and assign nominal sequential values.
            sorted_events = sort_events_by_timestamp(event_list)
            traces.append(sorted_events)
            element.clear()

            if max_traces is not None and len(traces) >= max_traces:
                break
    finally:
        close = getattr(context, "close", None)
        if close is not None:
            close()

    return traces

# Function to create a .xes file from the traces
def create_log_xes(traces, output_xes):
    # Build the XES as a string directly. negdis only parses the activity sequence and
    # ignores indentation, so we skip constructing the ElementTree (~30k nodes per call)
    # entirely; this is ~3x faster than building and serializing the tree. quoteattr
    # handles XML escaping of activity labels and values.
    parts = [
        "<?xml version='1.0' encoding='UTF-8'?>\n",
        '<log xes.version="1.0" xes.features="nested-attributes">',
    ]
    append = parts.append
    for trace, probability in traces:
        append("<trace>")
        for event, timestamp in trace:
            append(
                '<event><string key="concept:name" value=%s />'
                '<date key="time:timestamp" value=%s /></event>'
                % (quoteattr(str(event)), quoteattr(str(timestamp)))
            )
        append('<float key="probability" value=%s /></trace>' % quoteattr(str(probability)))
    append("</log>")
    with open(output_xes, "w", encoding="UTF-8") as f:
        f.write("".join(parts))


def create_log_text(traces, output_text):
    with open(output_text, "w", encoding="UTF-8") as f:
        for trace, _probability in traces:
            f.write(" ".join(str(event) for event, _timestamp in trace))
            f.write("\n")
