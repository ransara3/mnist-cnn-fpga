create_clock -name CLOCK_50 -period 20.000 [get_ports {CLOCK_50}]
derive_clock_uncertainty
# Human-visible status outputs have no external capture-clock requirement.
# Internal CPU, RAM, accelerator and system interfaces remain timed.
set_false_path -to [get_ports {LED[*]}]
