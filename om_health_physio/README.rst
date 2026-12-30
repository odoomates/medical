=============
Physiotherapy
=============

A prescribed series of sessions, what was done, how many are left.

**Stage: alpha.** Demo data only, no real patients. There are no screens yet.

What it does now
================

* A series holds the patient, therapist, prescriber (of the clinic, or a name and
  registration number), number of sessions and goal. It can continue an earlier one.
* Each session is a visit with a series and a number. A moved session keeps its number.
* Done, planned, missed, left and still to plan are computed from the sessions.
* A session can be missed. The series says whether that uses up one of the sessions;
  the company gives the default, which is off.
* More sessions than prescribed are flagged, or refused if the company says so.
* Care roles see the series of their patients and only practitioners change them.
  Reception, billing and the health manager read them without the goal.

Not there yet
=============

* Screens, settings page, planning a whole series, demo data
* Session notes

* Author: nikhilJ47 (https://github.com/nikhilJ47)
* What to build: PLAN.md, in this folder
* Who builds it, and the discussion: https://github.com/odoomates/medical/issues/33
