# Optional short test of the real Intel RAM simulation model.
# Run from the MNIST_CNN_RISCV root in Intel FPGA ModelSim.
catch {quit -sim}
onerror {abort}
if {![file exists ramfix_work]} {vlib ramfix_work}
vlog -work ramfix_work +define+USE_ALTERA_CPU_RAM rtl/cpu/cpu_ram32.v
vlog -work ramfix_work -sv sim/tb_cpu_ram_m9k.sv
vsim -L altera_mf_ver ramfix_work.tb_cpu_ram_m9k
run -all
