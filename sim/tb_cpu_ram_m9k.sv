`timescale 1ns/1ps
module tb_cpu_ram_m9k;
    reg clk = 0;
    always #10 clk = !clk;
    reg enable = 0;
    reg [12:0] address = 0;
    reg [31:0] write_data = 0;
    reg [3:0] write_strobe = 0;
    wire [31:0] read_data;
    reg [31:0] original [0:8191];
    integer i;
    reg [31:0] saved, updated;
    cpu_ram32 dut (.clk(clk), .enable(enable), .address(address),
                   .write_data(write_data), .write_strobe(write_strobe),
                   .read_data(read_data));
    task read_word(input [12:0] a, input [31:0] expected);
        begin
            @(negedge clk);
            enable = 1; address = a; write_strobe = 0;
            @(posedge clk); #2;
            if (read_data !== expected)
                $fatal(1, "RAM[%0d]: expected %h got %h", a, expected, read_data);
        end
    endtask
    task write_word(input [12:0] a, input [31:0] data, input [3:0] mask);
        begin
            @(negedge clk);
            enable = 1; address = a; write_data = data; write_strobe = mask;
            @(posedge clk); #2;
        end
    endtask
    initial begin
        $readmemh("firmware/cnn_cpu.hex", original);
        repeat (3) @(negedge clk);
        for (i = 0; i < 8192; i = i + 1) read_word(i, original[i]);
        $display("PASS: all 8192 initialized CPU RAM words matched");
        saved = original[8000];
        write_word(8000, 32'h12345678, 4'b1111);
        read_word(8000, 32'h12345678);
        updated = 32'h12345678;
        for (i = 0; i < 4; i = i + 1) begin
            write_word(8000, 32'haabbccdd, 4'b0001 << i);
            updated[8*i +: 8] = (32'haabbccdd >> (8*i));
            read_word(8000, updated);
        end
        @(negedge clk);
        enable = 0; write_strobe = 4'b1111; address = 8000; write_data = 0;
        repeat (4) @(posedge clk);
        #2;
        if (read_data !== updated) $fatal(1, "Output changed while disabled");
        read_word(8000, updated);
        write_word(8000, saved, 4'b1111);
        read_word(8000, saved);
        $display("PASS: byte writes, full-word writes and clock-enable hold");
        $display("CPU RAM CHECK PASSED");
        $stop;
    end
endmodule
