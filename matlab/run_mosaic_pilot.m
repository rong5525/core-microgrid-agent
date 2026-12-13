function run_mosaic_pilot()
% Execute a versioned design without modifying the saved Simulink model.
root = fileparts(fileparts(mfilename('fullpath')));
dest = fullfile(root,'runtime','mosaic_pilot');
if ~isfolder(dest), mkdir(dest); end
cache = fullfile(dest,'simulink_cache');
Simulink.fileGenControl('set','CacheFolder',cache,'CodeGenFolder',cache,'createDir',true);
p = readtable(fullfile(root,'matlab','inputs','learned_patterns_15min.csv'));
t = p.time_h;
z = zeros(size(t));
loadBank = [p.conventional_load_kw p.conventional_load_kw p.conventional_load_kw ...
    p.pv_home_load_kw p.battery_night_load_kw p.battery_low_load_kw p.pv_home_load_kw];
evBank = [z p.ev_delayed_kw p.ev_late_kw z z z p.ev_delayed_kw];
pvBank = [z z z p.pv_generation_kw z z p.pv_generation_kw];
batBank = [z z z z p.battery_night_net_kw p.battery_low_net_kw p.battery_night_net_kw];

model = 'CORE_LearnedPattern_Microgrid';
load_system(fullfile(root,'matlab',[model '.slx']));
finish = onCleanup(@() close_system(model,0));
rng(419,'twister');
n = 32;
rows = zeros(7*n,11);
reference = zeros(7,numel(t));
maxBalanceError = 0;
simulationSeconds = 0;
for profile = 1:7
    for sample = 1:n
        idx = (profile-1)*n + sample;
        scales = [0.8 + 0.4*rand(1,4) 0.85 + 0.3*rand()];
        if sample == 1, scales = ones(1,5); end
        load = loadBank(:,profile)*scales(1);
        ev = evBank(:,profile)*scales(2);
        pv = pvBank(:,profile)*scales(3);
        bat = batBank(:,profile)*scales(4);
        tariff = p.tariff_usd_per_kwh*scales(5);
        in = Simulink.SimulationInput(model);
        in = in.setVariable('load_ts',[t load]);
        in = in.setVariable('ev_ts',[t ev]);
        in = in.setVariable('pv_ts',[t pv]);
        in = in.setVariable('battery_ts',[t bat]);
        clock = tic;
        out = sim(in);
        simulationSeconds = simulationSeconds + toc(clock);
        net = out.get('net_grid_kw'); net = net(:);
        gi = out.get('grid_import_kw'); gi = gi(:);
        ge = out.get('grid_export_kw'); ge = ge(:);
        assert(numel(gi) == numel(t) && all(isfinite(gi)) && all(gi >= 0));
        assert(all(isfinite(ge)) && all(ge >= 0));
        maxBalanceError = max([maxBalanceError; abs(net-(load+ev-pv+bat)); abs(net-(gi-ge))]);
        rows(idx,:) = [profile sample scales trapz(t,gi) max(gi) trapz(t,gi.*tariff) trapz(t,ge)];
        if sample == 1, reference(profile,:) = gi; end
    end
end
assert(maxBalanceError < 1e-8);
writetable(array2table(rows,'VariableNames',{'profile','sample','load_scale','ev_scale', ...
    'pv_scale','battery_scale','tariff_scale','import_kwh','peak_kw','cost_usd','export_kwh'}), ...
    fullfile(dest,'simulink_labels.csv'));
writematrix([t reference.'],fullfile(dest,'simulink_reference_traces.csv'));
sv = ver('simulink');
meta = struct('matlab',version,'simulink',sv.Version,'model',[model '.slx'], ...
    'runs',size(rows,1),'simulation_seconds',simulationSeconds, ...
    'max_power_balance_error_kw',maxBalanceError);
fid = fopen(fullfile(dest,'simulink_run.json'),'w');
fprintf(fid,'%s\n',jsonencode(meta));
fclose(fid);
fprintf('MOSAIC_SIMULINK_OK %d runs, %.3f seconds inside sim()\n',meta.runs,simulationSeconds);
end
