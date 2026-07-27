from pyswip import Prolog
import time
import re

_prolog = None

def _get_prolog():
    global _prolog
    if _prolog is None:
        _prolog = Prolog()
        _prolog.consult('tstamp.pl')
    return _prolog

def run_prolog_query(query):
    prolog = _get_prolog()
    try:
        start_time = time.time()
        query_result = list(prolog.query(query))
        end_time = time.time()
        return query_result, end_time - start_time
    except Exception as e:
        print(f"Exception running Prolog query: {e}")
        return None, 0


def parse_prolog_result(prolog_output):
    result = []
    for entry in prolog_output:
        if 'Result' not in entry:
            continue

        for trace_str in entry['Result']:
            # trace_str looks like:
            #   ",([',(s, 1)', ',(r, 2)', … '(p, 21)'], 0.00019…)"
            m = re.match(
                r""".*                # anything before
                     \(\s*            # opening paren of tuple
                     \[               # opening bracket of list
                     (.*)             # 👉 group(1)=comma-separated event strings
                     \]\s*,\s*        # close list, comma
                     ([\d.eE+-]+)     # 👉 group(2)=the probability
                     \s*\)            # closing paren of tuple
                     """,
                trace_str,
                re.X
            )
            if not m:
                print(f"Could not parse trace: {trace_str}")
                continue

            events_blob, prob_str = m.group(1), m.group(2)
            prob = float(prob_str)

            # now pull out each (letter,position) inside events_blob
            pairs = re.findall(r"\(\s*'?([a-zA-Z][a-zA-Z_]*)'?\s*,\s*(\d+)\s*\)", events_blob)
            events = [(ev, int(idx)) for ev, idx in pairs]

            result.append((events, prob))

    #print(f"Parsed Prolog result: {result}")
    return result