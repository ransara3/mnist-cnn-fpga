// Synchronize active-low board keys and emit one event per debounced press.
module button_debounce #(
    parameter STABLE_CYCLES = 1000000 // 20 ms at 50 MHz.
) (
    input wire clk, resetn,
    input wire [2:0] keys_n,
    output reg [2:0] pressed
);
    (* async_reg = "true" *) reg [2:0] sync1, sync2;
    reg [2:0] stable;
    reg [19:0] count [0:2];
    integer i;
    always @(posedge clk) begin
        if (!resetn) begin
            sync1 <= 3'b111; sync2 <= 3'b111; stable <= 3'b111;
            pressed <= 0;
            for (i=0; i<3; i=i+1) count[i] <= 0;
        end else begin
            sync1 <= keys_n;
            sync2 <= sync1;
            pressed <= 0;
            for (i=0; i<3; i=i+1) begin
                if (sync2[i] == stable[i]) count[i] <= 0;
                else if (count[i] == STABLE_CYCLES-1) begin
                    stable[i] <= sync2[i]; count[i] <= 0;
                    if (!sync2[i]) pressed[i] <= 1;
                end else count[i] <= count[i] + 1'b1;
            end
        end
    end
endmodule
