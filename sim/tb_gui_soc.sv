`timescale 1ns/1ps
module tb_gui_soc;
    parameter IMAGE_DIGIT = 7;
    reg clk = 0;
    always #10 clk = !clk; // 50 MHz, same as the board.
    reg resetn = 0;
    reg [2:0] button_events = 0;
    wire [5:0] led_status;
    wire cpu_trap, bus_fault;
    wire uart_cs, uart_address, uart_read_n, uart_write_n;
    wire [31:0] uart_writedata;
    reg [31:0] uart_readdata;
    wire uart_waitrequest;
    riscv_cnn_soc dut (
        .clk(clk), .resetn(resetn), .led_status(led_status),
        .button_events(button_events),
        .cpu_trap(cpu_trap), .bus_fault(bus_fault),
        .uart_chipselect(uart_cs), .uart_address(uart_address),
        .uart_read_n(uart_read_n), .uart_write_n(uart_write_n),
        .uart_writedata(uart_writedata), .uart_readdata(uart_readdata),
        .uart_waitrequest(uart_waitrequest)
    );

    // Behavioural model of the exported Avalon JTAG UART registers.
    // No Intel-generated IP is required for this functional simulation.
    reg [7:0] rx_queue [0:4095];
    reg [7:0] tx_queue [0:4095];
    integer rx_head = 0, rx_tail = 0, tx_tail = 0, tx_read = 0;
    integer clocks = 0;
    assign uart_waitrequest = uart_cs && (clocks % 11 == 0);
    always @* begin
        uart_readdata = 0;
        if (uart_address)
            uart_readdata = 32'h00400000; // 64 free TX FIFO positions.
        else if (rx_head < rx_tail)
            uart_readdata = ((rx_tail-rx_head) << 16)
                          | 32'h00008000 | rx_queue[rx_head];
    end
    always @(posedge clk) begin
        if (resetn) begin
            clocks <= clocks + 1;
            if (uart_cs && !uart_waitrequest && !uart_address) begin
                if (!uart_read_n && rx_head < rx_tail)
                    rx_head <= rx_head + 1;
                if (!uart_write_n) begin
                    if (tx_tail >= 4096) $fatal(1, "TX queue overflow");
                    tx_queue[tx_tail] <= uart_writedata[7:0];
                    tx_tail <= tx_tail + 1;
                end
            end
            if (cpu_trap || bus_fault)
                $fatal(1, "CPU trap=%b bus_fault=%b pc=%h addr=%h",
                       cpu_trap, bus_fault, dut.cpu.reg_pc, dut.mem_addr);
            if (clocks == 100000000)
                $fatal(1, "Watchdog expired: pc=%h", dut.cpu.reg_pc);
            if (clocks > 0 && clocks % 1000000 == 0) begin
                $display("Simulation progress: %0d CPU clocks, pc=%h", clocks, dut.cpu.reg_pc);
                $fflush();
            end
        end
    end

    reg [7:0] pixels [0:783];
    reg signed [39:0] golden [0:9];
    reg [31:0] score_address [0:0];
    reg [7:0] packet [0:7];
    reg [7:0] received;
    reg [31:0] cpu_cycles, accel_cycles, core_cycles;
    integer expected_digit, cpu_prediction, accel_prediction;
    integer checksum;
    integer i, j, count, accelerator_scores = 0;
    reg checking_accelerator = 0;
    reg test_pass = 0;
    reg [8*24-1:0] processing_stage;
    reg signed [63:0] actual_cpu_score, expected_score;
    reg [31:0] cpu_score_word;
    string pixel_path, score_path;

    always @(posedge clk) begin
        if (resetn && checking_accelerator && dut.core.score_valid) begin
            if ($signed(dut.core.score_data) !==
                $signed(golden[dut.core.score_addr]))
                $fatal(1, "Accelerator class %0d score mismatch",
                       dut.core.score_addr);
            accelerator_scores = accelerator_scores + 1;
        end
    end

    task send_byte(input [7:0] value);
        begin
            @(negedge clk);
            if (rx_tail >= 4096) $fatal(1, "RX queue overflow");
            rx_queue[rx_tail] = value;
            rx_tail = rx_tail + 1;
        end
    endtask
    task take_byte(output [7:0] value);
        begin
            while (tx_read >= tx_tail) @(negedge clk);
            value = tx_queue[tx_read];
            tx_read = tx_read + 1;
        end
    endtask
    task expect_byte(input [7:0] value);
        reg [7:0] got;
        begin
            take_byte(got);
            if (got !== value)
                $fatal(1, "UART expected %02x got %02x", value, got);
        end
    endtask
    task upload_and_receive;
        begin
            send_byte("I");
            expect_byte("R");
            for (i = 0; i < 784; i = i + 32) begin
                for (j = 0; j < 32 && i+j < 784; j = j + 1)
                    send_byte(pixels[i+j]);
                expect_byte("A");
            end
            for (i = 0; i < 8; i = i + 1) take_byte(packet[i]);
            if (packet[0] !== "D" || packet[1] != expected_digit)
                $fatal(1, "Wrong result packet or prediction");
            if ({packet[7], packet[6]} !== (checksum & 16'hffff))
                $fatal(1, "Input checksum mismatch");
        end
    endtask

    reg [7:0] frame_payload [0:31];
    reg [15:0] crc, received_crc;
    integer frame_length, k;
    function [15:0] crc_byte(input [15:0] previous, input [7:0] value);
        reg [15:0] c; integer bit_number;
        begin
            c=previous ^ (value << 8);
            for (bit_number=0; bit_number<8; bit_number=bit_number+1)
                c=c[15] ? (c << 1)^16'h1021 : c << 1;
            crc_byte=c;
        end
    endfunction
    task expect_frame(input [7:0] kind, input integer length);
        begin
            expect_byte(8'ha5); expect_byte(8'h5a); expect_byte(kind);
            take_byte(received); frame_length=received;
            if (frame_length != length) $fatal(1, "Wrong event length");
            crc=crc_byte(crc_byte(16'hffff,kind),received);
            for(k=0;k<length;k=k+1) begin
                take_byte(frame_payload[k]); crc=crc_byte(crc,frame_payload[k]);
            end
            take_byte(received_crc[7:0]); take_byte(received_crc[15:8]);
            if(crc !== received_crc) $fatal(1,"Wrong event CRC");
        end
    endtask
    task key_event(input [2:0] value);
        begin
            @(negedge clk); button_events=value;
            @(negedge clk); button_events=0;
        end
    endtask
    task check_result(input [7:0] mode);
        begin
            expect_frame("F",20);
            if(frame_payload[0] != 1 || frame_payload[8] != mode || frame_payload[9] != expected_digit)
                $fatal(1,"Bad result mode, generation or prediction");
            if({frame_payload[19],frame_payload[18]} !== (checksum & 16'hffff))
                $fatal(1,"Bad result checksum");
            if(mode==2 && {frame_payload[17],frame_payload[16],frame_payload[15],frame_payload[14]} != 126760)
                $fatal(1,"Bad core clocks");
        end
    endtask
    initial begin
        $readmemh("vectors/digit_7/pixels.mem",pixels);
        $readmemh("vectors/digit_7/scores.mem",golden);
        $readmemh("firmware/cpu_scores_address.mem",score_address);
        expected_digit=7; checksum=0;
        for(i=0;i<784;i=i+1) checksum=checksum+pixels[i];
        repeat(8) @(negedge clk); resetn=1;
        send_byte("P"); expect_byte("K");
        send_byte("V"); expect_byte("V"); expect_byte(3);
        key_event(4); expect_frame("X",5);
        if(frame_payload[4] != 1) $fatal(1,"Expected no-image error");
        send_byte("U"); expect_byte("R");
        for(i=0;i<784;i=i+32) begin
            for(j=0;j<32 && i+j<784;j=j+1) send_byte(pixels[i+j]);
            expect_byte("A");
        end
        expect_byte("U");
        take_byte(received_crc[7:0]); take_byte(received_crc[15:8]);
        if(received_crc !== (checksum & 16'hffff)) $fatal(1,"Upload checksum");
        expect_byte(1); expect_byte(0); expect_byte(0); expect_byte(0);
        repeat(10000) @(negedge clk);
        if(tx_tail != tx_read || dut.core.busy || led_status != 6'h20)
            $fatal(1,"Upload unexpectedly started inference");
        $display("PASS: upload waits for a key; version and checksum verified"); $fflush();
        key_event(2); expect_frame("S",10);
        if(frame_payload[4]!=2 || frame_payload[5]!=1) $fatal(1,"KEY1 mode/source");
        check_result(2); expect_frame("E",9);
        // End-event TX precedes the firmware's final busy-key clear.
        repeat(20000) @(negedge clk);
        $display("PASS: KEY1 accelerator event, result, core clocks and CRC"); $fflush();
        key_event(4); expect_frame("S",10);
        if(frame_payload[4]!=3 || frame_payload[5]!=1) $fatal(1,"KEY2 mode/source");
        // A press while inference is busy must not queue another run.
        key_event(1);
        check_result(1); check_result(2); expect_frame("E",9);
        cpu_score_word=score_address[0] >> 2;
        for(i=0;i<10;i=i+1) begin
            actual_cpu_score={dut.ram.memory[cpu_score_word+2*i+1],dut.ram.memory[cpu_score_word+2*i]};
            expected_score=$signed(golden[i]);
            if(actual_cpu_score !== expected_score) $fatal(1,"CPU score mismatch");
        end
        repeat(10000) @(negedge clk);
        if(tx_tail!=tx_read) $fatal(1,"Busy key press queued another run");
        $display("GUI SOC PASSED: upload-only, button events, both results, CPU scores, CRC and no queued busy press");
        $finish;
    end
endmodule
