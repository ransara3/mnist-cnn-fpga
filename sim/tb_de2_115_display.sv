`timescale 1ns/1ps
module tb_de2_115_display;
    reg [3:0] digit;
    reg valid;
    wire [6:0] segments_n;
    digit_seven_segment dut (digit, valid, segments_n);
    reg [6:0] expected [0:9];
    integer i;
    initial begin
        // Which segments must light for each decimal digit, {g,f,e,d,c,b,a}.
        expected[0]=7'h3f; expected[1]=7'h06; expected[2]=7'h5b;
        expected[3]=7'h4f; expected[4]=7'h66; expected[5]=7'h6d;
        expected[6]=7'h7d; expected[7]=7'h07; expected[8]=7'h7f;
        expected[9]=7'h6f;
        for (i=0; i<16; i=i+1) begin
            digit=i; valid=0; #1;
            if (segments_n !== 7'h7f) $fatal(1, "Display must blank until complete");
            valid=1; #1;
            if (i<10) begin
                if ((~segments_n & 7'h7f) !== expected[i]) $fatal(1, "Wrong segments for %0d", i);
            end else if (segments_n !== 7'h7f) $fatal(1, "Invalid digit must blank");
        end
        $display("PASS: DE2-115 active-low decimal display and blanking");
        $finish;
    end
endmodule
