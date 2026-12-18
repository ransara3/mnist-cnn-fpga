`timescale 1ns/1ps
module tb_board_controls;
    reg clk=0; always #500 clk=~clk; // Fast debounce test.
    reg resetn=0;
    reg [2:0] keys_n=7;
    wire [2:0] pressed;
    button_debounce #(.STABLE_CYCLES(4)) buttons(clk,resetn,keys_n,pressed);
    integer events[0:2];
    integer i;
    always @(posedge clk) if(resetn) begin
        for(integer n=0;n<3;n=n+1) if(pressed[n]) events[n]=events[n]+1;
    end
    initial begin
        for(i=0;i<3;i=i+1) events[i]=0;
        repeat(3) @(negedge clk); resetn=1;
        for(i=0;i<3;i=i+1) begin
            keys_n[i]=0; @(negedge clk); keys_n[i]=1;
            repeat(12) @(negedge clk);
            if(events[i] != 0) $fatal(1,"Short key bounce was accepted");
            keys_n[i]=0; repeat(20) @(negedge clk);
            if(events[i] != 1) $fatal(1,"Held key should generate one event");
            keys_n[i]=1; repeat(12) @(negedge clk);
            if(events[i] != 1) $fatal(1,"Release must not generate an event");
        end
        $display("PASS: all three keys debounce; held keys do not repeat and releases do not trigger");
        $finish;
    end
    initial begin #30000000; $fatal(1,"Board controls watchdog"); end
endmodule
