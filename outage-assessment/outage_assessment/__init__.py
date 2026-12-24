"""Outage Assessment assessment and report publication for DIgSILENT PowerFactory 2026.

The start script runs as a ComPython in an active study case with a configured
ComStatsim and result variables. As a child of an IntReport it publishes
the report tables; a standalone run builds the tables without publishing.
PDF rendering is handled by PowerFactory.

The runtime uses Python's standard library, PowerFactory's Python module
and PyQt6 or PyQt5 for the optional case manager (QT_BINDING); the n-1 method
'Flow estimate' also needs numpy and scipy. All of them are loaded when they
are used, not when the package is imported.
Configuration defaults are defined in config and can be overridden in the case
manager or the saved case configuration.

Calculation, state restoration, result evaluation and report publication
run sequentially on the PowerFactory thread. Kept ElmRes copies support
subsequent evaluation without recalculation.
"""
