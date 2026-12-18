create_clock -name CLOCK_50 -period 20.000 [get_ports {CLOCK_50}]
derive_clock_uncertainty
# LEDs and the static seven-segment display have no external capture clock.
set_false_path -to [get_ports {LEDG[*] HEX0[*]}]
# Human-operated asynchronous keys enter a two-register synchronizer.
set_false_path -from [get_ports {KEY[*]}] -to [get_registers {*buttons*sync1*}]
