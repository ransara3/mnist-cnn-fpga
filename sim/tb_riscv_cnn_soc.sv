`timescale 1ns/1ps
module tb_riscv_cnn_soc;
    parameter IMAGE_DIGIT = 7;
    reg clk = 0;
    always #10 clk = !clk; // 50 MHz, same as the board.
    reg resetn = 0;
    wire [5:0] led_status;
    wire cpu_trap, bus_fault;
    wire uart_cs, uart_address, uart_read_n, uart_write_n;
    wire [31:0] uart_writedata;
    reg [31:0] uart_readdata;
    wire uart_waitrequest;
    riscv_cnn_soc dut (
        .clk(clk), .resetn(resetn), .led_status(led_status),
        .button_events(3'b0),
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

    initial begin
        processing_stage = "BOOT";
        cpu_cycles = 0; accel_cycles = 0; core_cycles = 0;
        cpu_prediction = -1; accel_prediction = -1;
        pixel_path = $sformatf("vectors/digit_%0d/pixels.mem", IMAGE_DIGIT);
        score_path = $sformatf("vectors/digit_%0d/scores.mem", IMAGE_DIGIT);
        $readmemh(pixel_path, pixels);
        $readmemh(score_path, golden);
        $readmemh("firmware/cpu_scores_address.mem", score_address);
        expected_digit = 0;
        checksum = 0;
        for (i = 0; i < 784; i = i + 1) checksum = checksum + pixels[i];
        for (i = 1; i < 10; i = i + 1)
            if (golden[i] > golden[expected_digit]) expected_digit = i;
        repeat (8) @(negedge clk);
        resetn = 1;
        send_byte("P"); expect_byte("K");
        $display("PASS: RISC-V firmware booted and answered JTAG ping");
        $fflush();

        processing_stage = "CPU SOFTWARE CNN";
        send_byte("C"); expect_byte("c");
        upload_and_receive();
        cpu_prediction = packet[1];
        cpu_cycles = {packet[5],packet[4],packet[3],packet[2]};
        if (cpu_cycles == 0) $fatal(1, "Zero CPU timing");
        // Check the actual 64-bit C score array in CPU RAM after execution.
        cpu_score_word = score_address[0] >> 2;
        for (i = 0; i < 10; i = i + 1) begin
            actual_cpu_score = {dut.ram.memory[cpu_score_word+2*i+1],
                                dut.ram.memory[cpu_score_word+2*i]};
            expected_score = $signed(golden[i]);
            if (actual_cpu_score !== expected_score)
                $fatal(1, "CPU class %0d score mismatch: %0d vs %0d",
                       i, actual_cpu_score, expected_score);
        end
        $display("PASS CPU: prediction=%0d, all 10 scores match, clocks=%0d",
                 cpu_prediction, cpu_cycles);

        processing_stage = "CPU PLUS ACCELERATOR";
        checking_accelerator = 1;
        send_byte("H"); expect_byte("h");
        upload_and_receive();
        accel_prediction = packet[1];
        accel_cycles = {packet[5],packet[4],packet[3],packet[2]};
        send_byte("T"); expect_byte("T");
        for (i = 0; i < 4; i = i + 1) begin
            take_byte(received);
            core_cycles[8*i +: 8] = received;
        end
        if (accelerator_scores != 10 || core_cycles != 126760)
            $fatal(1, "Unexpected accelerator score count or core clocks");
        if (accel_cycles <= core_cycles)
            $fatal(1, "Accelerated timing must include CPU handoff overhead");
        if (led_status !== (6'h30 | expected_digit))
            $fatal(1, "LED result/status mismatch");
        $display("PASS ACCELERATOR: prediction=%0d, all 10 scores match, clocks=%0d",
                 accel_prediction, accel_cycles);
        $display("Accelerator core clocks=%0d", core_cycles);
        $display("SIMULATED CPU/accelerated speedup=%0.3fx",
                 1.0*cpu_cycles/accel_cycles);
        $display("CPU + CNN SOC SIMULATION PASSED (functional UART model)");
        processing_stage = "COMPLETE";
        test_pass = 1;
        repeat (20) @(negedge clk);
        $stop;
    end
endmodule
