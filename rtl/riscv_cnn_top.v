module riscv_cnn_top (
    input wire CLOCK_50,
    output wire [7:0] LED
);
    reg [15:0] reset_pipe = 16'b0;
    always @(posedge CLOCK_50)
        reset_pipe <= {reset_pipe[14:0], 1'b1};
    wire resetn = &reset_pipe;
    wire [5:0] status;
    wire trap, fault;
    assign LED = {fault, trap, status};
    wire chipselect, address, read_n, write_n, waitrequest;
    wire [31:0] writedata, readdata;

    riscv_cnn_soc soc (
        .clk(CLOCK_50), .resetn(resetn), .led_status(status),
        .button_events(3'b0),
        .cpu_trap(trap), .bus_fault(fault),
        .uart_chipselect(chipselect), .uart_address(address),
        .uart_read_n(read_n), .uart_write_n(write_n),
        .uart_writedata(writedata), .uart_readdata(readdata),
        .uart_waitrequest(waitrequest)
    );
    jtag_link uart (
        .clk_clk(CLOCK_50), .reset_reset_n(resetn),
        .uart_chipselect(chipselect), .uart_address(address),
        .uart_read_n(read_n), .uart_write_n(write_n),
        .uart_writedata(writedata), .uart_readdata(readdata),
        .uart_waitrequest(waitrequest)
    );
endmodule
