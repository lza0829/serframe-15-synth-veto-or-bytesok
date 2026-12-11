`timescale 1ns/1ps
`include "uart_params.vh"

// 测试台内故障注入发送器：与 uart_tx 同一套节拍 FSM，仅在装入时按 flip_mask
// 翻转数据位，用于“收字成列损坏”反向对照（时序仍为标称分频）。
module tb_flip_tx (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       tick,
    input  wire       start,
    input  wire [7:0] data,
    input  wire [7:0] flip_mask,
    input  wire       parity_bit,
    input  wire       use_parity,
    output reg        busy,
    output reg        line_out,
    output reg        done
);
    reg [3:0]  state;
    reg [7:0]  shift;
    reg [3:0]  bit_idx;
    reg        par_lat;

    localparam S_IDLE  = 4'd0;
    localparam S_START = 4'd1;
    localparam S_DATA  = 4'd2;
    localparam S_PAR   = 4'd3;
    localparam S_STOP  = 4'd4;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= S_IDLE; busy <= 1'b0; line_out <= 1'b1; done <= 1'b0;
            shift <= 8'h00; bit_idx <= 4'd0; par_lat <= 1'b0;
        end else begin
            done <= 1'b0;
            case (state)
                S_IDLE: begin
                    line_out <= 1'b1; busy <= 1'b0;
                    if (start) begin
                        shift    <= data ^ flip_mask;
                        par_lat  <= parity_bit;
                        bit_idx  <= 4'd0;
                        busy     <= 1'b1;
                        line_out <= 1'b0;
                        state    <= S_START;
                    end
                end
                S_START: if (tick) begin
                    line_out <= shift[0];
                    shift    <= {1'b0, shift[7:1]};
                    bit_idx  <= 4'd1;
                    state    <= S_DATA;
                end
                S_DATA: if (tick) begin
                    line_out <= shift[0];
                    shift    <= {1'b0, shift[7:1]};
                    if (bit_idx == 4'd7) begin
                        bit_idx <= 4'd0;
                        state   <= use_parity ? S_PAR : S_STOP;
                    end else bit_idx <= bit_idx + 1'b1;
                end
                S_PAR: if (tick) begin
                    line_out <= par_lat;
                    state    <= S_STOP;
                end
                S_STOP: if (tick) begin
                    line_out <= 1'b1; busy <= 1'b0; done <= 1'b1; state <= S_IDLE;
                end
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule

// 综合晾单 × 通关并卷：五套样本的风险波形仿真门。
// 每个样本逐套驱动真实成帧通路（好帧直接用 uart_top，与 tb_uart_loop 同节拍）
// 与综合/合装旁路钩，打印机器可解析的 CHECK / RISK_ENTRY / SAMPLE_SUMMARY 行；
// 任何与设计预期不符都以 RISK_WAVE_FAIL 结束且不打印 TB_PASS，脚本据此判门失败。
module tb_risk_wave;
    reg clk, rst_n;
    initial clk = 0;
    always #1 clk = ~clk;

    // 看门狗，防止激励失配时挂死
    initial begin
        #200000;
        $display("RISK_WAVE_FAIL watchdog_timeout");
        $finish;
    end

    // ---------- 标称好帧通路：直接使用出厂 uart_top 环回（与发沿线拍同骨） ----------
    reg         g_start;
    reg  [7:0]  g_din;
    wire        g_line, g_tx_busy, g_tx_done;
    wire [7:0]  g_rx_data;
    wire        g_rx_busy, g_rx_done, g_ferr, g_perr, g_brk, g_sticky;

    uart_top dut_good (
        .clk(clk), .rst_n(rst_n), .tx_start(g_start), .tx_data(g_din),
        .use_parity(1'b1), .odd_mode(1'b0), .loopback(1'b1), .ext_line_in(1'b1),
        .line_out(g_line), .tx_busy(g_tx_busy), .tx_done(g_tx_done),
        .rx_data(g_rx_data), .rx_busy(g_rx_busy), .rx_done(g_rx_done),
        .frame_err(g_ferr), .parity_err(g_perr), .break_seen(g_brk), .sticky(g_sticky)
    );

    // 独立标称节拍监测：证明发沿线拍位格为 4 个 clk
    wire tick_e;
    integer gap_e, measured_e;
    baud_gen #(.DIV(4)) bg_edge (.clk(clk), .rst_n(rst_n), .enable(1'b1), .tick(tick_e));
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin gap_e <= 0; measured_e <= 0; end
        else if (tick_e) begin measured_e <= gap_e + 1; gap_e <= 0; end
        else gap_e <= gap_e + 1;
    end

    // ---------- 收字损坏通路：标称时序 + 翻转最低位（真实 uart_rx 收） ----------
    wire        tick_f;
    reg  [7:0]  f_din;
    wire        f_par;
    reg         f_start;
    wire        f_line, f_tx_busy, f_tx_done;
    wire [7:0]  f_rx_data;
    wire        f_rx_busy, f_rx_done, f_ferr, f_perr;
    integer gap_f, measured_f;

    baud_gen #(.DIV(4)) bg_flip (.clk(clk), .rst_n(rst_n), .enable(1'b1), .tick(tick_f));
    parity_unit par_flip (.data(f_din), .odd_mode(1'b0), .parity_bit(f_par));
    tb_flip_tx tx_flip (
        .clk(clk), .rst_n(rst_n), .tick(tick_f), .start(f_start), .data(f_din),
        .flip_mask(8'h01), .parity_bit(f_par), .use_parity(1'b1),
        .busy(f_tx_busy), .line_out(f_line), .done(f_tx_done)
    );
    uart_rx rx_flip (
        .clk(clk), .rst_n(rst_n), .tick(tick_f), .line_in(f_line),
        .use_parity(1'b1), .expect_odd(1'b0),
        .busy(f_rx_busy), .data(f_rx_data), .frame_err(f_ferr),
        .parity_err(f_perr), .done(f_rx_done)
    );
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin gap_f <= 0; measured_f <= 0; end
        else if (tick_f) begin measured_f <= gap_f + 1; gap_f <= 0; end
        else gap_f <= gap_f + 1;
    end

    // ---------- 发沿损坏通路：DIV=2 偏密（真实 uart_tx 发） ----------
    wire        tick_d;
    reg  [7:0]  d_din;
    wire        d_par;
    reg         d_start;
    wire        d_line, d_tx_busy, d_tx_done;
    integer gap_d, measured_d;

    baud_gen #(.DIV(2)) bg_dense (.clk(clk), .rst_n(rst_n), .enable(1'b1), .tick(tick_d));
    parity_unit par_dense (.data(d_din), .odd_mode(1'b0), .parity_bit(d_par));
    uart_tx tx_dense (
        .clk(clk), .rst_n(rst_n), .tick(tick_d), .start(d_start), .data(d_din),
        .parity_bit(d_par), .use_parity(1'b1),
        .busy(d_tx_busy), .line_out(d_line), .done(d_tx_done)
    );
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin gap_d <= 0; measured_d <= 0; end
        else if (tick_d) begin measured_d <= gap_d + 1; gap_d <= 0; end
        else gap_d <= gap_d + 1;
    end

    // ---------- 锁存风险钩 sticky_err 与合装钩 batch_lane（真实挂接驱动） ----------
    reg         stk_err, stk_clear;
    wire        stk_held;
    reg  [3:0]  bat_id;
    reg         bat_bad;
    wire [3:0]  bat_accept;
    wire        bat_reject;

    sticky_err u_sticky (
        .clk(clk), .rst_n(rst_n), .err_pulse(stk_err), .clear(stk_clear), .sticky(stk_held)
    );
    batch_lane u_batch (
        .clk(clk), .rst_n(rst_n), .pack_id(bat_id), .pack_bad(bat_bad),
        .accepted_id(bat_accept), .reject(bat_reject)
    );

    // 复位节拍严格对齐 tb_uart_loop：4 个负沿后释放，
    // 随后帧任务的第一个 @(negedge) 即驱动 start，保证 tick 相位落在已验证窗口。
    task automatic do_reset;
        begin
            rst_n = 0;
            g_start = 0; f_start = 0; d_start = 0;
            g_din = 8'h00; f_din = 8'hA5; d_din = 8'hA5;
            stk_err = 0; stk_clear = 0; bat_id = 4'd0; bat_bad = 0;
            repeat (4) @(negedge clk);
            rst_n = 1;
        end
    endtask

    task automatic send_good;
        input integer idx;
        input [7:0] b;
        begin
            @(negedge clk);
            g_din = b; g_start = 1'b1;
            @(negedge clk);
            g_start = 1'b0;
            wait (g_rx_done === 1'b1);
            @(negedge clk);
            if (g_rx_data !== b || g_ferr || g_perr) begin
                $display("RISK_WAVE_FAIL idx=%0d good_frame got=%02h expect=%02h fe=%b pe=%b",
                         idx, g_rx_data, b, g_ferr, g_perr);
                $finish;
            end
            $display("CHECK idx=%0d channel=tx_edge ok=1 detail=good_loopback_%02h_spacing_clk=%0d",
                     idx, b, measured_e);
            $display("CHECK idx=%0d channel=rx_bytes ok=1 detail=got=%02h_expect=%02h",
                     idx, g_rx_data, b);
        end
    endtask

    task automatic run_flip_rx_bad;
        input integer idx;
        begin
            @(negedge clk);
            f_din = 8'hA5; f_start = 1'b1;
            @(negedge clk);
            f_start = 1'b0;
            wait (f_rx_done === 1'b1);
            @(negedge clk);
            // 翻转最低位：A5 -> A4，且奇偶位仍按原字节给出，必报奇偶错
            if (f_rx_data !== 8'hA4 || f_perr !== 1'b1 || f_ferr !== 1'b0) begin
                $display("RISK_WAVE_FAIL idx=%0d flip_inject got=%02h pe=%b fe=%b",
                         idx, f_rx_data, f_perr, f_ferr);
                $finish;
            end
            $display("CHECK idx=%0d channel=tx_edge ok=1 detail=nominal_div4_spacing_clk=%0d",
                     idx, measured_f);
            $display("CHECK idx=%0d channel=rx_bytes ok=0 detail=got=A4_expect=A5_parity_err=1", idx);
        end
    endtask

    task automatic run_dense_tx_bad;
        input integer idx;
        begin
            @(negedge clk);
            d_din = 8'hA5; d_start = 1'b1;
            @(negedge clk);
            d_start = 1'b0;
            wait (d_tx_done === 1'b1);
            repeat (6) @(posedge clk);
            if (measured_d !== 2) begin
                $display("RISK_WAVE_FAIL idx=%0d dense_spacing measured=%0d expect=2", idx, measured_d);
                $finish;
            end
            $display("CHECK idx=%0d channel=tx_edge ok=0 detail=measured_spacing_clk=%0d_expect=4_dense",
                     idx, measured_d);
        end
    endtask

    task automatic sticky_one_pulse_held;
        input integer idx;
        begin
            stk_clear = 0; stk_err = 0;
            @(negedge clk);
            stk_err = 1'b1;
            @(negedge clk);
            stk_err = 1'b0;
            repeat (4) @(posedge clk);
            if (stk_held !== 1'b1) begin
                $display("RISK_WAVE_FAIL idx=%0d sticky_not_held", idx);
                $finish;
            end
            $display("RISK_ENTRY idx=%0d code=STICKY_HELD_NO_CLEAR severity=1 detail=sticky_held_after_pulse_clear_tied_off", idx);
        end
    endtask

    task automatic sticky_two_pulses_held;
        input integer idx;
        begin
            stk_clear = 0; stk_err = 0;
            @(negedge clk); stk_err = 1'b1; @(negedge clk); stk_err = 1'b0;
            repeat (2) @(posedge clk);
            @(negedge clk); stk_err = 1'b1; @(negedge clk); stk_err = 1'b0;
            repeat (4) @(posedge clk);
            if (stk_held !== 1'b1) begin
                $display("RISK_WAVE_FAIL idx=%0d sticky_not_held_hard", idx);
                $finish;
            end
            $display("RISK_ENTRY idx=%0d code=STICKY_HELD_NO_CLEAR severity=1 detail=repeated_error_pulses_sticky_held", idx);
        end
    endtask

    task automatic batch_good_pack;
        input integer idx;
        input [3:0] pid;
        begin
            @(negedge clk); bat_id = pid; bat_bad = 1'b0;
            @(posedge clk); @(negedge clk);
            if (bat_accept !== pid || bat_reject !== 1'b0) begin
                $display("RISK_WAVE_FAIL idx=%0d batch_good pid=%0d accept=%0d rej=%b",
                         idx, pid, bat_accept, bat_reject);
                $finish;
            end
        end
    endtask

    task automatic batch_bad_pack_reject;
        input integer idx;
        input [3:0] pid;
        begin
            @(negedge clk); bat_id = pid; bat_bad = 1'b1;
            @(posedge clk); @(negedge clk);
            if (bat_reject !== 1'b1 || bat_accept !== 4'd0) begin
                $display("RISK_WAVE_FAIL idx=%0d batch_bad pid=%0d accept=%0d rej=%b",
                         idx, pid, bat_accept, bat_reject);
                $finish;
            end
            $display("RISK_ENTRY idx=%0d code=BATCH_BAD_PACK_REJECT severity=2 detail=bad_pack_%0d_rejected_accepted_id_0", idx, pid);
        end
    endtask

    task automatic hooks_clean;
        input integer idx;
        begin
            stk_err = 0; stk_clear = 1'b1;
            repeat (2) @(posedge clk);
            stk_clear = 1'b0;
            repeat (2) @(posedge clk);
            if (stk_held !== 1'b0) begin
                $display("RISK_WAVE_FAIL idx=%0d clean_sticky_unexpected", idx);
                $finish;
            end
            batch_good_pack(idx, 4'd1);
            $display("RISK_CLEAN idx=%0d hooks=sticky_err+batch_lane_no_risk", idx);
        end
    endtask

    integer idx;
    initial begin
        // 样本 1：risk_latch_soft（轻组，单条风险，两帧齐整）
        idx = 1;
        do_reset;
        $display("SAMPLE_BEGIN idx=%0d tag=risk_latch_soft", idx);
        send_good(idx, 8'hA5);
        sticky_one_pulse_held(idx);
        batch_good_pack(idx, 4'd2);
        $display("SAMPLE_SUMMARY idx=%0d tx=1 rx=1 risk_entries=1 severity=1", idx);
        $display("SAMPLE_END idx=%0d", idx);

        // 样本 2：risk_latch_hard（重组，两条风险、最高严重度 2，两帧齐整）
        idx = 2;
        do_reset;
        $display("SAMPLE_BEGIN idx=%0d tag=risk_latch_hard", idx);
        send_good(idx, 8'h3C);
        sticky_two_pulses_held(idx);
        batch_bad_pack_reject(idx, 4'd3);
        $display("SAMPLE_SUMMARY idx=%0d tx=1 rx=1 risk_entries=2 severity=2", idx);
        $display("SAMPLE_END idx=%0d", idx);

        // 样本 3：green_all（综合晾单全绿正向对照）
        idx = 3;
        do_reset;
        $display("SAMPLE_BEGIN idx=%0d tag=green_all", idx);
        send_good(idx, 8'h00);
        hooks_clean(idx);
        $display("SAMPLE_SUMMARY idx=%0d tx=1 rx=1 risk_entries=0 severity=0", idx);
        $display("SAMPLE_END idx=%0d", idx);

        // 样本 4：green_rx_broken（晾单全绿，仅收字成列坏）
        idx = 4;
        do_reset;
        $display("SAMPLE_BEGIN idx=%0d tag=green_rx_broken", idx);
        run_flip_rx_bad(idx);
        hooks_clean(idx);
        $display("SAMPLE_SUMMARY idx=%0d tx=1 rx=0 risk_entries=0 severity=0", idx);
        $display("SAMPLE_END idx=%0d", idx);

        // 样本 5：green_tx_broken（晾单全绿，仅发沿线拍坏；先跑好帧取收字列证据）
        idx = 5;
        do_reset;
        $display("SAMPLE_BEGIN idx=%0d tag=green_tx_broken", idx);
        send_good(idx, 8'h3C);
        run_dense_tx_bad(idx);
        hooks_clean(idx);
        $display("SAMPLE_SUMMARY idx=%0d tx=0 rx=1 risk_entries=0 severity=0", idx);
        $display("SAMPLE_END idx=%0d", idx);

        $display("RISK_WAVE_GATE samples=5 risk_samples=2 severe_max=2 reverse_controls=2");
        $display("TB_PASS risk_wave");
        $finish;
    end
endmodule
