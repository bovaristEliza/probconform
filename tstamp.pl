:- use_module(library(pita)).
:- pita.

:- begin_lpad.
% input: a trace made as [ (a,PosA,0.5), b, (c,PosC0.9), d ]
% expected output: different traces with different probabilities, as
%per distribution semantics
get_trace([], []).

get_trace([(Ev,Pos, 1)|T], [(Ev,Pos)|Tail] ) :-
    get_trace(T, Tail).

get_trace([(Ev,Pos,PEv)|T], [(Ev,Pos)|Tail] ) : PEv :-
    PEv \= 1,
    get_trace(T, Tail).

get_trace([(_,_,PEv)|T], Tail) : RPEv :-
    RPEv is 1-PEv,
    RPEv > 0,
    get_trace(T, Tail).

get_trace([Ev|T],[Ev|Tail]) :-
    functor(Ev,Ev,0),
    get_trace(T, Tail).

:- end_lpad.

test4(Trace, Result) :-
    findall((R,P), prob(get_trace(Trace, R), P), Result).
%test4(Result) :-
    %findall((R,P), prob(get_trace([('program_admission', '2025-01-14T15:23:51.000+01:00', 1.0), ('preanesthesia', '2025-01-14T15:23:52.000+01:00', 1.0), ('carbohydrate_loading', '2025-01-14T15:23:53.000+01:00', 1.0), ('fasting', '2025-01-14T15:23:54.000+01:00', 1.0), ('bowel_preparation', '2025-01-14T15:23:55.000+01:00', 1.0), ('thromboprophylaxis', '2025-01-14T15:23:56.000+01:00', 1.0), ('antibiotic_prophylaxis', '2025-01-14T15:23:57.000+01:00', 1.0), ('counseling', '2025-01-14T15:23:58.000+01:00', 1.0), ('start_surgery', '2025-01-14T15:23:59.000+01:00', 1.0), ('laparoscopy', '2025-01-14T15:24:00.000+01:00', 1.0), ('end_surgery', '2025-01-14T15:24:01.000+01:00', 1.0), ('audit', '2025-01-14T15:24:02.000+01:00', 0.95), ('gut_stimulation', '2025-01-14T15:24:03.000+01:00', 1.0), ('early_catheter_removal', '2025-01-14T15:24:04.000+01:00', 1.0), ('early_mobilization', '2025-01-14T15:24:05.000+01:00', 1.0), ('nasogastric_tube_removal', '2025-01-14T15:24:06.000+01:00', 1.0), ('multimodal_analgesia', '2025-01-14T15:24:07.000+01:00', 1.0), ('normothermia', '2025-01-14T15:24:08.000+01:00', 1.0), ('abdominal_drainage', '2025-01-14T15:24:09.000+01:00', 1.0), ('ponv', '2025-01-14T15:24:10.000+01:00', 1.0), ('normovolemia', '2025-01-14T15:24:11.000+01:00', 1.0)], R),P), Result).

% [('program_admission', 156, 1.0), ('preanesthesia', 234, 1.0), ('carbohydrate_loading', 178, 1.0), ('fasting', 345, 1.0), ('bowel_preparation', 289, 1.0), ('antibiotic_prophylaxis', 412, 1.0), ('counseling', 167, 1.0), ('thromboprophylaxis', 398, 1.0), ('start_surgery', 245, 1.0), ('laparoscopy', 321, 1.0), ('end_surgery', 456, 1.0), ('audit', 189, 0.95), ('gut_stimulation', 267, 1.0), ('early_catheter_removal', 378, 1.0), ('early_mobilization', 198, 1.0), ('nasogastric_tube_removal', 445, 1.0), ('multimodal_analgesia', 287, 1.0), ('normothermia', 356, 1.0), ('abdominal_drainage', 223, 1.0), ('ponv', 312, 1.0), ('normovolemia', 278, 1.0)]