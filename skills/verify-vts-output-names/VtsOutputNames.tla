---------------------------- MODULE VtsOutputNames ----------------------------
(* Model of tools/video-to-srt-cli/src/video_to_srt_cli/library.py
   allocate_output_name, plus the later SRT write in pipeline.py.

   One allocate_output_name call is one step: the real function holds
   _OUTPUT_NAME_LOCK for the whole body. Folder mode still runs several
   videos in a ThreadPoolExecutor, so two allocate calls can finish
   before either write_srt_file. *)
EXTENDS TLC

CONSTANTS Jobs, MutantIgnoreOwned

Sha == [j \in Jobs |-> IF j = "B" THEN "shaB" ELSE "shaA"]
Stem == [j \in Jobs |-> "clip"]

VARIABLES pc, names, chosen, srtTitles, reserved

vars == <<pc, names, chosen, srtTitles, reserved>>

NoTitle == "none"
Base == "clip"
Alt == "clip-2"

TitleTaken(title) ==
  (* library.py _title_taken: an existing .srt, a library/title directory,
     or a title already stored for this library under the cache titles file. *)
  title \in srtTitles \/ title \in reserved

Candidate(job) ==
  IF ~TitleTaken(Stem[job]) THEN Base ELSE Alt

Owned(job) == names[Sha[job]]

Allocate(job) ==
  /\ pc[job] = "alloc"
  /\ \/ /\ ~MutantIgnoreOwned
        /\ Owned(job) /= NoTitle
        /\ chosen' = [chosen EXCEPT ![job] = Owned(job)]
        /\ UNCHANGED <<names, srtTitles, reserved>>
     \/ /\ \/ MutantIgnoreOwned
           \/ Owned(job) = NoTitle
        /\ names' = [names EXCEPT ![Sha[job]] = Candidate(job)]
        /\ chosen' = [chosen EXCEPT ![job] = Candidate(job)]
        /\ reserved' = reserved \cup {Candidate(job)}
        /\ UNCHANGED srtTitles
  /\ pc' = [pc EXCEPT ![job] = "write"]

WriteSrt(job) ==
  /\ pc[job] = "write"
  /\ srtTitles' = srtTitles \cup {chosen[job]}
  /\ pc' = [pc EXCEPT ![job] = "done"]
  /\ UNCHANGED <<names, chosen, reserved>>

Init ==
  /\ pc = [j \in Jobs |-> "alloc"]
  /\ names = [s \in {Sha[j] : j \in Jobs} |-> NoTitle]
  /\ chosen = [j \in Jobs |-> NoTitle]
  /\ srtTitles = {}
  /\ reserved = {}

Next ==
  \/ \E j \in Jobs: Allocate(j)
  \/ \E j \in Jobs: WriteSrt(j)

Spec == Init /\ [][Next]_vars

TypeOK ==
  /\ pc \in [Jobs -> {"alloc", "write", "done"}]
  /\ chosen \in [Jobs -> {NoTitle, Base, Alt}]
  /\ srtTitles \subseteq {Base, Alt}
  /\ reserved \subseteq {Base, Alt}

SameContentSameTitle ==
  \A j, k \in Jobs:
    (chosen[j] /= NoTitle /\ chosen[k] /= NoTitle /\ Sha[j] = Sha[k])
      => chosen[j] = chosen[k]

DifferentContentDifferentTitle ==
  \A j, k \in Jobs:
    (chosen[j] /= NoTitle /\ chosen[k] /= NoTitle /\ Sha[j] /= Sha[k])
      => chosen[j] /= chosen[k]

=============================================================================
