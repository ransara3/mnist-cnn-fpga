// DE2-115 board adapter. The shared CPU/CNN design still runs at 50 MHz.
module de2_115_riscv_cnn_top (
    input wire CLOCK_50,
    input wire [2:0] KEY,
    output wire [8:0] LEDG,
    output wire [6:0] HEX0
);
    reg [15:0] reset_pipe = 16'b0;
    always @(posedge CLOCK_50) reset_pipe <= {reset_pipe[14:0], 1'b1};
    wire resetn = &reset_pipe;
    wire [5:0] status;
    wire trap, fault;
    wire [2:0] pressed;
    wire chipselect, address, read_n, write_n, waitrequest;
    wire [31:0] writedata, readdata;
    button_debounce buttons (.clk(CLOCK_50), .resetn(resetn), .keys_n(KEY), .pressed(pressed));
    riscv_cnn_soc soc (
        .clk(CLOCK_50), .resetn(resetn), .button_events(pressed),
        .led_status(status), .cpu_trap(trap), .bus_fault(fault),
        .uart_chipselect(chipselect), .uart_address(address),
        .uart_read_n(read_n), .uart_write_n(write_n),
        .uart_writedata(writedata), .uart_readdata(readdata), .uart_waitrequest(waitrequest)
    );
    jtag_link uart (
        .clk_clk(CLOCK_50), .reset_reset_n(resetn),
        .uart_chipselect(chipselect), .uart_address(address),
        .uart_read_n(read_n), .uart_write_n(write_n),
        .uart_writedata(writedata), .uart_readdata(readdata), .uart_waitrequest(waitrequest)
    );
    // [3:0] digit, [4] complete, [5] received, [6] trap, [7] bus fault.
    // LEDG[8] indicates that the configuration has been loaded.
    assign LEDG = {1'b1, fault, trap, status};
    // The one display shows whichever path completed most recently.
    digit_seven_segment display (
        .digit(status[3:0]), .valid(status[4]), .segments_n(HEX0)
    );
endmodule

// DE2-115 segments are active low, indexed {g,f,e,d,c,b,a}.
module digit_seven_segment (
    input wire [3:0] digit,
    input wire valid,
    output reg [6:0] segments_n
);
    always @* begin
        segments_n = 7'b1111111;
        if (valid) begin
            case (digit)
                0: segments_n = 7'b1000000;
                1: segments_n = 7'b1111001;
                2: segments_n = 7'b0100100;
                3: segments_n = 7'b0110000;
                4: segments_n = 7'b0011001;
                5: segments_n = 7'b0010010;
                6: segments_n = 7'b0000010;
                7: segments_n = 7'b1111000;
                8: segments_n = 7'b0000000;
                9: segments_n = 7'b0010000;
                default: segments_n = 7'b1111111;
            endcase
        end
    end
endmodule
