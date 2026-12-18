module cpu_ram32 #(
    parameter INIT_FILE = "firmware/cnn_cpu.hex",
    parameter INIT_BYTE0 = "firmware/cnn_cpu_byte0.mif",
    parameter INIT_BYTE1 = "firmware/cnn_cpu_byte1.mif",
    parameter INIT_BYTE2 = "firmware/cnn_cpu_byte2.mif",
    parameter INIT_BYTE3 = "firmware/cnn_cpu_byte3.mif"
) (
    input wire clk,
    input wire enable,
    input wire [12:0] address,
    input wire [31:0] write_data,
    input wire [3:0] write_strobe,
    output wire [31:0] read_data
);
`ifdef USE_ALTERA_CPU_RAM
    // Explicit embedded RAM for Quartus 16.1. Four byte banks avoid
    // inference of a 32 KiB byte-write register/multiplexer network.
    // CPU ignores RAM read data on stores; read-during-write is unspecified.
    genvar lane;
    generate for (lane = 0; lane < 4; lane = lane + 1) begin : byte_bank
        localparam BANK_INIT = lane == 0 ? INIT_BYTE0 :
                              lane == 1 ? INIT_BYTE1 :
                              lane == 2 ? INIT_BYTE2 : INIT_BYTE3;
        altsyncram #(
            .operation_mode("SINGLE_PORT"),
            .intended_device_family("Cyclone IV E"),
            .ram_block_type("M9K"),
            .width_a(8), .widthad_a(13), .numwords_a(8192),
            .width_byteena_a(1), .byte_size(8),
            .outdata_reg_a("UNREGISTERED"),
            .outdata_aclr_a("NONE"),
            .clock_enable_input_a("NORMAL"),
            .clock_enable_output_a("BYPASS"),
            .read_during_write_mode_port_a("DONT_CARE"),
            .power_up_uninitialized("FALSE"),
            .init_file(BANK_INIT),
            .lpm_type("altsyncram")
        ) bank (
            .clock0(clk), .clock1(1'b1),
            .clocken0(enable), .clocken1(1'b1),
            .clocken2(1'b1), .clocken3(1'b1),
            .aclr0(1'b0), .aclr1(1'b0),
            .address_a(address), .addressstall_a(1'b0),
            .data_a(write_data[8*lane +: 8]),
            .wren_a(write_strobe[lane]), .rden_a(1'b1),
            .byteena_a(1'b1), .q_a(read_data[8*lane +: 8]),
            .address_b(1'b0), .addressstall_b(1'b0),
            .data_b(1'b0), .wren_b(1'b0), .rden_b(1'b0),
            .byteena_b(1'b1)
        );
    end endgenerate
`else
    // Portable behavioural model used by the existing CPU testbench.
    // Keep memory at this scope for its score-array checks.
    reg [31:0] memory [0:8191];
    reg [31:0] read_q;
    assign read_data = read_q;
    initial $readmemh(INIT_FILE, memory);
    always @(posedge clk) begin
        if (enable) begin
            read_q <= memory[address];
            if (write_strobe[0]) memory[address][7:0] <= write_data[7:0];
            if (write_strobe[1]) memory[address][15:8] <= write_data[15:8];
            if (write_strobe[2]) memory[address][23:16] <= write_data[23:16];
            if (write_strobe[3]) memory[address][31:24] <= write_data[31:24];
        end
    end
`endif
endmodule
