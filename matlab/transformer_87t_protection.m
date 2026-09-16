%% 87T Percentage-Biased Differential Protection (20 MVA, 132/33 kV Dyn11)
% Validates Dyn11 vector-group phase compensation, dual-slope bias,
% and 2nd-harmonic magnetizing inrush restraint.

clear; clc;

S_rated = 20e6;     % 20 MVA
V_hv    = 132e3;    % 132 kV
V_lv    = 33e3;     % 33 kV
I_hv_n  = S_rated / (sqrt(3) * V_hv);
I_lv_n  = S_rated / (sqrt(3) * V_lv);

I_pickup = 0.25;
slope1   = 0.25;
slope2   = 0.65;
Ir_bp    = 2.0;
H2_limit = 0.15;

M_dyn11 = (1/sqrt(3)) * [1 -1 0; 0 1 -1; -1 0 1];
mk_phasor = @(mag, deg) mag * exp(1j * deg2rad([deg; deg - 120; deg + 120]));

cases = {
    'Normal Rated Load',      mk_phasor(1.0, 0),  mk_phasor(1.0, 150),  0.02;
    'External Fault (CT OK)', mk_phasor(4.5, 0),  mk_phasor(4.5, 150),  0.03;
    'Magnetizing Inrush',     mk_phasor(3.2, 0),  mk_phasor(0.0, 0),    0.26;
    'Internal 3-Ph Fault',    mk_phasor(3.8, 0),  mk_phasor(0.2, 150),  0.04;
};

fprintf('20 MVA 132/33 kV Dyn11 87T Validation (I_hv=%.1f A, I_lv=%.1f A)\n', I_hv_n, I_lv_n);
fprintf('%-24s | %8s | %8s | %8s | %s\n', 'Scenario', 'Id (pu)', 'Ir (pu)', 'H2 Ratio', 'Decision');
fprintf('%s\n', repmat('-', 1, 70));

for k = 1:size(cases, 1)
    name  = cases{k, 1};
    I_hv  = cases{k, 2};
    I_lvC = M_dyn11 * cases{k, 3};
    h2    = cases{k, 4};

    Id = max(abs(I_hv + I_lvC));
    Ir = max(0.5 * (abs(I_hv) + abs(I_lvC)));

    if Ir <= Ir_bp
        thresh = max(I_pickup, slope1 * Ir);
    else
        thresh = max(I_pickup, slope1 * Ir_bp) + slope2 * (Ir - Ir_bp);
    end

    if Id > thresh && h2 < H2_limit
        decision = 'TRIP (1-2 cycles)';
    elseif Id > thresh && h2 >= H2_limit
        decision = 'RESTRAINED (Inrush)';
    else
        decision = 'NO TRIP';
    end

    fprintf('%-24s | %8.3f | %8.3f | %8.2f | %s\n', name, Id, Ir, h2, decision);
end
