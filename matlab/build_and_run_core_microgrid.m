function build_and_run_core_microgrid(projectRoot, caseCount)
% Build and batch-run a reproducible 24-hour Simulink microgrid model.
% All generated inputs/results are SYNTHETIC DEMO, not measured customer data.
if nargin < 1 || strlength(projectRoot) == 0
    projectRoot = fileparts(fileparts(mfilename('fullpath')));
end
if nargin < 2, caseCount = 64; end
projectRoot = char(projectRoot);
matlabDir = fullfile(projectRoot, 'matlab');
resultDir = fullfile(matlabDir, 'results');
if ~exist(resultDir, 'dir'), mkdir(resultDir); end
model = 'CORE_Local_Microgrid_24h';
modelPath = fullfile(matlabDir, [model '.slx']);
if bdIsLoaded(model), close_system(model, 0); end
if exist(modelPath, 'file'), delete(modelPath); end
new_system(model);
set_param(model, 'Solver', 'FixedStepDiscrete', 'FixedStep', '1', 'StartTime', '0', 'StopTime', '23', 'SaveOutput', 'off');

add_block('simulink/Sources/From Workspace', [model '/Load'], 'VariableName', 'load_ts', 'Interpolate', 'off', 'Position', [30 45 145 75]);
add_block('simulink/Sources/From Workspace', [model '/PV'], 'VariableName', 'pv_ts', 'Interpolate', 'off', 'Position', [30 105 145 135]);
add_block('simulink/Sources/From Workspace', [model '/BatteryNet'], 'VariableName', 'battery_ts', 'Interpolate', 'off', 'Position', [30 165 145 195]);
add_block('simulink/Sources/From Workspace', [model '/Tariff'], 'VariableName', 'price_ts', 'Interpolate', 'off', 'Position', [30 300 145 330]);
add_block('simulink/Math Operations/Sum', [model '/NetDemand'], 'Inputs', '+--', 'Position', [205 88 235 172]);
add_block('simulink/Discontinuities/Saturation', [model '/GridImport'], 'LowerLimit', '0', 'UpperLimit', 'grid_limit_kw', 'Position', [295 90 395 120]);
add_block('simulink/Math Operations/Sum', [model '/GridShortfall'], 'Inputs', '+-', 'Position', [440 145 470 185]);
add_block('simulink/Discontinuities/Saturation', [model '/Unserved'], 'LowerLimit', '0', 'UpperLimit', 'inf', 'Position', [520 145 615 175]);
add_block('simulink/Math Operations/Gain', [model '/NegateNet'], 'Gain', '-1', 'Position', [295 220 395 250]);
add_block('simulink/Discontinuities/Saturation', [model '/Curtailment'], 'LowerLimit', '0', 'UpperLimit', 'inf', 'Position', [440 220 540 250]);
add_block('simulink/Math Operations/Product', [model '/HourlyCost'], 'Position', [455 80 500 115]);
names = {'Grid_kW','Unserved_kW','Curtailment_kW','Cost_USD'};
vars = {'grid_kw','unserved_kw','curtail_kw','cost_usd'};
ys = [35 140 215 290];
for i = 1:numel(names)
    add_block('simulink/Sinks/To Workspace', [model '/' names{i}], 'VariableName', vars{i}, 'SaveFormat', 'Array', 'LimitDataPoints', 'off', 'Position', [680 ys(i) 800 ys(i)+30]);
end
add_line(model,'Load/1','NetDemand/1'); add_line(model,'PV/1','NetDemand/2'); add_line(model,'BatteryNet/1','NetDemand/3');
add_line(model,'NetDemand/1','GridImport/1'); add_line(model,'NetDemand/1','GridShortfall/1'); add_line(model,'GridImport/1','GridShortfall/2');
add_line(model,'GridShortfall/1','Unserved/1'); add_line(model,'NetDemand/1','NegateNet/1'); add_line(model,'NegateNet/1','Curtailment/1');
add_line(model,'GridImport/1','HourlyCost/1'); add_line(model,'Tariff/1','HourlyCost/2');
add_line(model,'GridImport/1','Grid_kW/1'); add_line(model,'Unserved/1','Unserved_kW/1'); add_line(model,'Curtailment/1','Curtailment_kW/1'); add_line(model,'HourlyCost/1','Cost_USD/1');
save_system(model, modelPath);

rng(20261209, 'twister');
rows = zeros(caseCount, 11);
for k = 1:caseCount
    dailyLoad = 180 + rand()*1620; peakFactor = 0.8 + rand()*1.8; tempC = -8 + rand()*46;
    pvCap = rand()*520; solarFactor = 0.18 + rand()*0.9; battCap = rand()*900; battPower = 20 + rand()*280;
    price = 0.08 + rand()*0.26; peakMult = 1 + rand()*2.8; grid_limit_kw = 35 + rand()*385; %#ok<NASGU>
    [loadV,pvV,battV,priceV] = localProfiles(dailyLoad,peakFactor,tempC,pvCap,solarFactor,battCap,battPower,price,peakMult);
    t = (0:23)'; load_ts=[t loadV]; pv_ts=[t pvV]; battery_ts=[t battV]; price_ts=[t priceV]; %#ok<NASGU>
    simOut = sim(model, 'ReturnWorkspaceOutputs', 'on');
    grid = localValues(simOut.get('grid_kw')); unserved = localValues(simOut.get('unserved_kw')); curtail = localValues(simOut.get('curtail_kw')); cost = localValues(simOut.get('cost_usd'));
    renewableFraction = max(0,min(1,(sum(pvV)-sum(curtail))/max(sum(loadV)-sum(unserved),eps)));
    rows(k,:) = [k dailyLoad pvCap battCap grid_limit_kw sum(grid) max(grid) sum(cost) renewableFraction sum(unserved) sum(curtail)];
end
T = array2table(rows, 'VariableNames', {'case_id','daily_load_input_kwh','pv_capacity_kw','battery_capacity_kwh','grid_limit_kw','daily_grid_import_kwh','peak_grid_import_kw','daily_cost_usd','renewable_fraction','unserved_energy_kwh','curtailed_energy_kwh'});
T.synthetic_demo(:) = true;
writetable(T, fullfile(resultDir, 'simulink_batch_results_SYNTHETIC_DEMO.csv'));
save(fullfile(resultDir, 'simulink_batch_results.mat'), 'T');
fid=fopen(fullfile(resultDir,'SIMULINK_RUN_PROVENANCE.txt'),'w'); fprintf(fid,'Executed with MATLAB %s\nSimulink %s\nCases %d\nUTC %s\nAll inputs are SYNTHETIC DEMO.\n',version,ver('simulink').Version,caseCount,char(datetime('now','TimeZone','UTC'))); fclose(fid);
close_system(model,0);
fprintf('SIMULINK_BATCH_OK model=%s cases=%d result=%s\n', modelPath, caseCount, resultDir);
end

function [loadV,pvV,battV,priceV] = localProfiles(dailyLoad,peakFactor,tempC,pvCap,solarFactor,battCap,battPower,basePrice,peakMult)
h=(0:23)'; raw=.42+.38*peakFactor*exp(-.5*((h-8.5)/2.1).^2)+.58*peakFactor*exp(-.5*((h-18.5)/2.8).^2)+.42*(h>=9 & h<=16);
tempMult=1+.012*max(tempC-24,0)+.009*max(16-tempC,0); loadV=raw/sum(raw)*dailyLoad*tempMult;
pvV=max(0,sin(pi*min(max((h-6)/12,0),1)).^1.55).*(.92+.08*cos((h-13)*pi/5))*solarFactor*pvCap;
priceV=ones(24,1)*basePrice; priceV(h>=16 & h<21)=basePrice*peakMult; priceV(h<6)=basePrice*.72;
battV=zeros(24,1); eta=sqrt(.90); energy=.5*battCap;
for j=1:24
    net=loadV(j)-pvV(j);
    if net<0
        charge=min([-net battPower max((.9*battCap-energy)/eta,0)]); battV(j)=-charge; energy=energy+charge*eta;
    else
        discharge=min([net battPower max((energy-.1*battCap)*eta,0)]); battV(j)=discharge; energy=energy-discharge/eta;
    end
end
end

function v=localValues(x)
if isa(x,'timeseries'), v=x.Data; elseif size(x,2)>1, v=x(:,end); else, v=x; end
v=v(:);
end

