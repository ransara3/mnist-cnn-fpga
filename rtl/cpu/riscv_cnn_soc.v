module riscv_cnn_soc #(
    parameter FIRMWARE_FILE = "firmware/cnn_cpu.hex"
) (
    input wire clk,
    input wire resetn,
    input wire [2:0] button_events,
    output reg [5:0] led_status,
    output wire cpu_trap,
    output reg bus_fault,
    output wire uart_chipselect,
    output wire uart_address,
    output wire uart_read_n,
    output wire uart_write_n,
    output wire [31:0] uart_writedata,
    input wire [31:0] uart_readdata,
    input wire uart_waitrequest
);
    wire mem_valid, mem_instr;
    wire [31:0] mem_addr, mem_wdata, mem_rdata;
    wire [3:0] mem_wstrb;
    reg mem_ready;
    reg response_ram;
    reg [31:0] mmio_rdata;
    wire [31:0] ram_rdata;
    reg [31:0] clock_counter;
    reg [2:0] button_pending;

    picorv32 #(
        .PROGADDR_RESET(32'h00000000),
        .STACKADDR(32'h00008000),
        .ENABLE_COUNTERS(0),
        .ENABLE_REGS_DUALPORT(1),
        .BARREL_SHIFTER(1),
        .COMPRESSED_ISA(0),
        .ENABLE_MUL(1),
        .ENABLE_FAST_MUL(1),
        .ENABLE_DIV(1),
        .ENABLE_IRQ(0)
    ) cpu (
        .clk(clk), .resetn(resetn), .trap(cpu_trap),
        .mem_valid(mem_valid), .mem_instr(mem_instr),
        .mem_ready(mem_ready), .mem_addr(mem_addr),
        .mem_wdata(mem_wdata), .mem_wstrb(mem_wstrb),
        .mem_rdata(mem_rdata),
        .pcpi_wr(1'b0), .pcpi_rd(32'b0),
        .pcpi_wait(1'b0), .pcpi_ready(1'b0), .irq(32'b0)
    );

    wire request = resetn && mem_valid && !mem_ready;
    wire ram_selected = mem_addr[31:15] == 0;
    wire uart_selected = mem_addr == 32'h10000000
                      || mem_addr == 32'h10000004;
    wire write_access = |mem_wstrb;
    assign mem_rdata = response_ram ? ram_rdata : mmio_rdata;

    cpu_ram32 #(.INIT_FILE(FIRMWARE_FILE)) ram (
        .clk(clk), .enable(request && ram_selected),
        .address(mem_addr[14:2]), .write_data(mem_wdata),
        .write_strobe(mem_wstrb), .read_data(ram_rdata)
    );

    assign uart_chipselect = request && uart_selected;
    assign uart_address = mem_addr[2];
    assign uart_read_n = !(uart_chipselect && !write_access);
    assign uart_write_n = !(uart_chipselect && write_access);
    assign uart_writedata = mem_wdata;

    reg [15:0] pixel_address;
    reg [7:0] pixel_data;
    reg pixel_we, accelerator_start, accelerator_done;
    wire accelerator_busy, accelerator_done_pulse;
    wire [3:0] prediction;
    wire [31:0] accelerator_cycles;
    cnn_core core (
        .clk(clk), .resetn(resetn), .start(accelerator_start),
        .pixel_we(pixel_we), .pixel_addr(pixel_address),
        .pixel_data(pixel_data), .busy(accelerator_busy),
        .done(accelerator_done_pulse), .cycles(accelerator_cycles),
        .prediction(prediction),
        .score_valid(), .score_addr(), .score_data()
    );

    always @(posedge clk) begin
        if (!resetn) begin
            mem_ready <= 0;
            response_ram <= 0;
            mmio_rdata <= 0;
            clock_counter <= 0;
            led_status <= 0;
            bus_fault <= 0;
            button_pending <= 0;
            pixel_address <= 0;
            pixel_data <= 0;
            pixel_we <= 0;
            accelerator_start <= 0;
            accelerator_done <= 0;
        end else begin
            // Acknowledge each native CPU transaction exactly once.
            mem_ready <= 0;
            pixel_we <= 0;
            accelerator_start <= 0;
            clock_counter <= clock_counter + 1'b1;
            button_pending <= button_pending | button_events;
            if (accelerator_done_pulse) accelerator_done <= 1;

            if (request) begin
                if (ram_selected) begin
                    response_ram <= 1;
                    mem_ready <= 1;
                end else if (uart_selected) begin
                    if (!uart_waitrequest) begin
                        response_ram <= 0;
                        mmio_rdata <= uart_readdata;
                        mem_ready <= 1;
                    end
                end else begin
                    response_ram <= 0;
                    mem_ready <= 1;
                    mmio_rdata <= 0;
                    case (mem_addr)
                        32'h20000000:
                            mmio_rdata <= clock_counter;
                        32'h30000000: begin
                            mmio_rdata <= {30'b0, accelerator_done,
                                           accelerator_busy};
                            if (write_access && mem_wstrb[0]
                                && mem_wdata[0]) begin
                                if (!accelerator_busy) begin
                                    accelerator_start <= 1;
                                    accelerator_done <= 0;
                                end else bus_fault <= 1;
                            end
                        end
                        32'h30000004: begin
                            mmio_rdata <= {16'b0, pixel_address};
                            if (write_access) pixel_address <= mem_wdata[15:0];
                        end
                        32'h30000008: begin
                            if (write_access && mem_wstrb[0]) begin
                                if (!accelerator_busy && pixel_address < 784) begin
                                    pixel_data <= mem_wdata[7:0];
                                    pixel_we <= 1;
                                end else bus_fault <= 1;
                            end
                        end
                        32'h3000000c:
                            mmio_rdata <= {28'b0, prediction};
                        32'h30000010:
                            mmio_rdata <= accelerator_cycles;
                        32'h40000000: begin
                            mmio_rdata <= {26'b0, led_status};
                            if (write_access && mem_wstrb[0])
                                led_status <= mem_wdata[5:0];
                        end
                        32'h50000000: begin
                            mmio_rdata <= {29'b0, button_pending};
                            if (write_access && mem_wstrb[0])
                                button_pending <= (button_pending & ~mem_wdata[2:0]) | button_events;
                        end
                        default: begin
                            bus_fault <= 1;
                            mmio_rdata <= 32'hdeadbeef;
                        end
                    endcase
                end
            end
        end
    end
endmodule
