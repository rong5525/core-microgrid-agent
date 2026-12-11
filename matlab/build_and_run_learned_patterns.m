function build_and_run_learned_patterns(projectRoot)
% Build and execute a reduced, auditable Simulink companion to the detailed
% six-house Simscape model in F:\Projects\core\agent_try.
%
% The detailed source model is never modified. This companion uses the same
% community power-balance boundary while accepting learned 15-minute user
% profiles. It produces six single-pattern runs plus an unmanaged/managed
% six-house feeder comparison. Numerical metrics are written to CSV.

if nargin < 1 || strlength(projectRoot) == 0
    projectRoot = fileparts(fileparts(mfilename('fullpath')));
end
inputCsv = fullfile(projectRoot,'matlab','inputs','learned_patterns_15min.csv');
resultDir = fullfile(projectRoot,'matlab','results_learned_patterns');
if ~exist(resultDir,'dir'), mkdir(resultDir); end

model = 'CORE_LearnedPattern_Microgrid';
modelPath = fullfile(projectRoot,'matlab',[model '.slx']);
if bdIsLoaded(model), close_system(model,0); end
if exist(modelPath,'file'), delete(modelPath); end

tbl = readtable(inputCsv,'VariableNamingRule','preserve');
t = tbl.time_h;
dt = 0.25;

new_system(model);
set_param(model,'SolverType','Fixed-step','Solver','FixedStepDiscrete', ...
    'FixedStep','0.25','StartTime','0','StopTime','24', ...
    'SaveTime','on','TimeSaveName','tout','SignalLogging','on');

add_block('simulink/Sources/From Workspace',[model '/Household load'], ...
    'VariableName','load_ts','Interpolate','on','Position',[35 60 170 90]);
add_block('simulink/Sources/From Workspace',[model '/EV charging'], ...
    'VariableName','ev_ts','Interpolate','on','Position',[35 125 170 155]);
add_block('simulink/Sources/From Workspace',[model '/PV generation'], ...
    'VariableName','pv_ts','Interpolate','on','Position',[35 190 170 220]);
add_block('simulink/Sources/From Workspace',[model '/Battery net charge'], ...
    'VariableName','battery_ts','Interpolate','on','Position',[35 255 170 285]);
add_block('simulink/Math Operations/Sum',[model '/Community power balance'], ...
    'Inputs','++-+','IconShape','rectangular','Position',[270 115 345 235]);
add_block('simulink/Discontinuities/Saturation',[model '/Grid import'], ...
    'LowerLimit','0','UpperLimit','inf','Position',[455 115 555 155]);
add_block('simulink/Math Operations/Gain',[model '/Reverse net power'], ...
    'Gain','-1','Position',[410 225 465 255]);
add_block('simulink/Discontinuities/Saturation',[model '/Grid export'], ...
    'LowerLimit','0','UpperLimit','inf','Position',[520 220 620 260]);
add_block('simulink/Sinks/To Workspace',[model '/NetGrid_kW'], ...
    'VariableName','net_grid_kw','SaveFormat','Array','Position',[700 55 820 85]);
add_block('simulink/Sinks/To Workspace',[model '/GridImport_kW'], ...
    'VariableName','grid_import_kw','SaveFormat','Array','Position',[700 120 820 150]);
add_block('simulink/Sinks/To Workspace',[model '/GridExport_kW'], ...
    'VariableName','grid_export_kw','SaveFormat','Array','Position',[700 225 820 255]);

add_line(model,'Household load/1','Community power balance/1');
add_line(model,'EV charging/1','Community power balance/2');
add_line(model,'PV generation/1','Community power balance/3');
add_line(model,'Battery net charge/1','Community power balance/4');
add_line(model,'Community power balance/1','Grid import/1');
add_line(model,'Community power balance/1','Reverse net power/1');
add_line(model,'Reverse net power/1','Grid export/1');
add_line(model,'Community power balance/1','NetGrid_kW/1');
add_line(model,'Grid import/1','GridImport_kW/1');
add_line(model,'Grid export/1','GridExport_kW/1');

note = Simulink.Annotation(model, sprintf(['CORE learned-pattern community microgrid\n' ...
    'Grid = household + EV - PV + battery net charge\n' ...
    'Positive battery = charging; negative = discharging\n' ...
    'Profiles: measured public data; tariff and policy: synthetic demonstration']));
note.Position = [260 20 650 85];
save_system(model,modelPath);
% Seed all From Workspace variables before model compilation/printing.
z = zeros(height(tbl),1);
load_ts=[t z]; ev_ts=[t z]; pv_ts=[t z]; battery_ts=[t z]; %#ok<NASGU>
assignin('base','load_ts',load_ts); assignin('base','ev_ts',ev_ts);
assignin('base','pv_ts',pv_ts); assignin('base','battery_ts',battery_ts);
set_param(model,'SimulationCommand','update');
print(['-s' model],'-dpng','-r220',fullfile(resultDir,'Figure_Simulink_Model.png'));

conv = tbl.conventional_load_kw;
cases = [ ...
    makecase('Conventional',conv,z,z,z,'MEASURED_PROFILE'), ...
    makecase('EV delayed overnight',conv,tbl.ev_delayed_kw,z,z,'COMPONENT_COMPOSITION'), ...
    makecase('EV late evening',conv,tbl.ev_late_kw,z,z,'COMPONENT_COMPOSITION'), ...
    makecase('Conventional plus PV',tbl.pv_home_load_kw,z,tbl.pv_generation_kw,z,'JOINT_MEASURED_PROFILE'), ...
    makecase('Battery night cycle',tbl.battery_night_load_kw,z,z,tbl.battery_night_net_kw,'JOINT_MEASURED_PROFILE'), ...
    makecase('Battery low cycling',tbl.battery_low_load_kw,z,z,tbl.battery_low_net_kw,'JOINT_MEASURED_PROFILE')];

rows = cell(numel(cases),9);
allGrid = zeros(height(tbl),numel(cases));
for i=1:numel(cases)
    c=cases(i);
    [g,gi,ge] = runone(model,t,c.load,c.ev,c.pv,c.battery);
    allGrid(:,i)=g;
    energyImport=trapz(t,gi);
    energyExport=trapz(t,ge);
    cost=trapz(t,gi.*tbl.tariff_usd_per_kwh);
    renewableFraction=max(0,min(1,trapz(t,c.pv)/(trapz(t,c.load+c.ev)+eps)));
    rows(i,:)={c.name,c.evidence,energyImport,max(gi),cost,energyExport,renewableFraction, ...
        trapz(t,max(c.battery,0)),trapz(t,max(-c.battery,0))};
end
results=cell2table(rows,'VariableNames',{'scenario','evidence_type','grid_import_kwh','peak_grid_import_kw', ...
    'operating_cost_usd','grid_export_kwh','renewable_fraction','battery_charge_kwh','battery_discharge_kwh'});
writetable(results,fullfile(resultDir,'six_pattern_simulink_results.csv'));

% Six-house feeder: H1 conventional; two EV component-composed houses; one
% joint PV home; and two joint battery homes.
unmanagedLoad = conv + conv + conv + tbl.pv_home_load_kw + tbl.battery_night_load_kw + tbl.battery_low_load_kw;
unmanagedEV = tbl.ev_delayed_kw + tbl.ev_late_kw;
unmanagedPV = tbl.pv_generation_kw;
unmanagedBattery = tbl.battery_night_net_kw + tbl.battery_low_net_kw;
[unmanagedNet,unmanagedImport,unmanagedExport] = runone(model,t,unmanagedLoad,unmanagedEV,unmanagedPV,unmanagedBattery);

% Demonstration policy: preserve the two EVs' daily energy but valley-fill
% only low-tariff overnight and PV-rich midday windows. Add a balanced
% community energy-bank rule: 6 kWh charge at midday and 6 kWh discharge
% during 17:00-21:00. This is a policy experiment, not learned preference.
policyBattery=zeros(size(t));
policyBattery(t>=10 & t<15)=1.2;
policyBattery(t>=17 & t<21)=-1.5;
policyBattery(end)=policyBattery(1);
managedBattery=unmanagedBattery+policyBattery;
baseForScheduling=unmanagedLoad-unmanagedPV+managedBattery;
managedEV=zeros(size(t));
candidate=find(((t>=0 & t<6) | (t>=10 & t<16)) & t<24);
evEnergy=trapz(t,unmanagedEV);
increment=0.01;
nSteps=round(evEnergy/dt/increment);
for step=1:nSteps
    [~,local]=min(baseForScheduling(candidate)+managedEV(candidate));
    managedEV(candidate(local))=managedEV(candidate(local))+increment;
end
managedEV(end)=managedEV(1);
[managedNet,managedImport,managedExport] = runone(model,t,unmanagedLoad,managedEV,unmanagedPV,managedBattery);

policy=table( ...
    ["Unmanaged";"Managed"], ...
    [trapz(t,unmanagedImport);trapz(t,managedImport)], ...
    [max(unmanagedImport);max(managedImport)], ...
    [trapz(t,unmanagedImport.*tbl.tariff_usd_per_kwh);trapz(t,managedImport.*tbl.tariff_usd_per_kwh)], ...
    [trapz(t,unmanagedExport);trapz(t,managedExport)], ...
    'VariableNames',{'policy','grid_import_kwh','peak_grid_import_kw','operating_cost_usd','grid_export_kwh'});
writetable(policy,fullfile(resultDir,'community_policy_comparison.csv'));

curves=table(t,unmanagedNet,managedNet,unmanagedImport,managedImport,unmanagedEV,managedEV, ...
    unmanagedBattery,managedBattery,tbl.pv_generation_kw,tbl.tariff_usd_per_kwh, ...
    'VariableNames',{'time_h','unmanaged_net_kw','managed_net_kw','unmanaged_import_kw','managed_import_kw', ...
    'unmanaged_ev_kw','managed_ev_kw','unmanaged_battery_kw','managed_battery_kw','pv_kw','tariff_usd_per_kwh'});
writetable(curves,fullfile(resultDir,'community_policy_timeseries.csv'));

caseCurves=array2table([t allGrid],'VariableNames',[{'time_h'},matlab.lang.makeValidName({cases.name})]);
writetable(caseCurves,fullfile(resultDir,'six_pattern_grid_timeseries.csv'));

fid=fopen(fullfile(resultDir,'SIMULINK_EXECUTION_PROVENANCE.txt'),'w');
fprintf(fid,'ACTUAL SIMULINK EXECUTION\n');
fprintf(fid,'MATLAB %s\n',version);
sv=ver('simulink'); fprintf(fid,'Simulink %s\n',sv.Version);
fprintf(fid,'Executed %s\n',char(datetime('now','TimeZone','America/New_York')));
fprintf(fid,'Source detailed model (READ ONLY): F:\\Projects\\core\\agent_try\\mgp_rongheng_roy_example_01_run.slx\n');
fprintf(fid,'Companion model: %s\n',modelPath);
fprintf(fid,'Inputs: measured public profile shapes; H1 scaled to 12 kWh/day. Tariff and policy are SYNTHETIC DEMO.\n');
fprintf(fid,'EV houses are explicit component-composition projections, not same-home joint measurements.\n');
fclose(fid);

save(fullfile(resultDir,'simulink_learned_pattern_results.mat'),'results','policy','curves','caseCurves');
save_system(model); close_system(model,0);
fprintf('CORE_LEARNED_PATTERN_SIMULINK_OK %s\n',resultDir);
end

function c=makecase(name,load,ev,pv,battery,evidence)
c=struct('name',name,'load',load,'ev',ev,'pv',pv,'battery',battery,'evidence',evidence);
end

function [net,gi,ge]=runone(model,t,load,ev,pv,battery)
load_ts=[t load]; ev_ts=[t ev]; pv_ts=[t pv]; battery_ts=[t battery]; %#ok<NASGU>
assignin('base','load_ts',load_ts); assignin('base','ev_ts',ev_ts);
assignin('base','pv_ts',pv_ts); assignin('base','battery_ts',battery_ts);
out=sim(model,'ReturnWorkspaceOutputs','on');
net=out.get('net_grid_kw'); gi=out.get('grid_import_kw'); ge=out.get('grid_export_kw');
net=net(:); gi=gi(:); ge=ge(:);
if numel(net)~=numel(t)
    error('Unexpected Simulink output length: %d versus %d',numel(net),numel(t));
end
end
