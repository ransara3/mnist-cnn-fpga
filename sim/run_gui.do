catch {quit -sim}
onerror {abort}
if {![file exists work]} {vlib work}
vlog rtl/cpu/picorv32.v rtl/cpu/cpu_ram32.v rtl/cpu/riscv_cnn_soc.v
vlog rtl/mac16_acc40.v rtl/conv_layer.v rtl/pool_relu.v rtl/fc_layer.v rtl/cnn_core.v
vlog -sv sim/tb_gui_soc.sv
vsim -voptargs=+acc work.tb_gui_soc
add wave sim:/tb_gui_soc/button_events
add wave sim:/tb_gui_soc/led_status
add wave sim:/tb_gui_soc/lcd_text
add wave sim:/tb_gui_soc/cpu_trap
add wave sim:/tb_gui_soc/bus_fault
run -all
