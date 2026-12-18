# Run with the ModelSim working directory set to MNIST_CNN_RISCV.
transcript file sim/riscv_cnn_transcript.log
transcript on
catch {quit -sim}
onerror {abort}
if {![file exists work]} {vlib work}
vlog rtl/cpu/picorv32.v
vlog rtl/cpu/cpu_ram32.v rtl/cpu/riscv_cnn_soc.v
vlog rtl/mac16_acc40.v rtl/conv_layer.v rtl/pool_relu.v
vlog rtl/fc_layer.v rtl/cnn_core.v
vlog -sv sim/tb_riscv_cnn_soc.sv
vsim -voptargs=+acc work.tb_riscv_cnn_soc
add wave -radix ascii sim:/tb_riscv_cnn_soc/processing_stage
add wave -radix decimal sim:/tb_riscv_cnn_soc/expected_digit
add wave -radix decimal sim:/tb_riscv_cnn_soc/cpu_prediction
add wave -radix decimal sim:/tb_riscv_cnn_soc/accel_prediction
add wave -radix unsigned sim:/tb_riscv_cnn_soc/cpu_cycles
add wave -radix unsigned sim:/tb_riscv_cnn_soc/accel_cycles
add wave -radix unsigned sim:/tb_riscv_cnn_soc/core_cycles
add wave sim:/tb_riscv_cnn_soc/test_pass
add wave sim:/tb_riscv_cnn_soc/cpu_trap
add wave sim:/tb_riscv_cnn_soc/bus_fault
run -all
wave zoom full
