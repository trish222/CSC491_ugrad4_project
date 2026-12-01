-- Tune the course Lua ezr on a NASA93 proposal simulator.
local ezr_path, data_path, tuning_path, evaluation_path = table.unpack(arg)
assert(evaluation_path, "usage: lua tune_ezr.lua EZR_LUA NASA_CSV TUNING_CSV EVALUATION_CSV")
package.path = ezr_path:gsub("[^/]*$", "") .. "?.lua;" .. package.path
local ezr = dofile(ezr_path)
-- The course reducer keeps the first equal-scoring cut. Offer symbolic
-- cuts in category order so Lua's hash iteration cannot break seed replay.
local symbolic_cuts = ezr.SYM.cuts
function ezr.SYM.cuts(column, xy, total, accumulator, best)
  local candidates = {}
  symbolic_cuts(column, xy, total, accumulator, function(candidate)
    candidates[#candidates + 1] = candidate
  end)
  for _, candidate in ipairs(ezr.keysort(candidates, function(cut)
    return tostring(cut[3])
  end)) do best(candidate) end
end

local options = {"few", "p", "keepf", "leaf", "maxd", "more", "stop"}
local defaults = {}
for _, name in ipairs(options) do defaults[name] = ezr.the[name] end
local ranges = {
  few = {3, 5, 8, 12}, p = {1, 2, 3}, keepf = {.4, .55, .66, .8},
  leaf = {2, 3, 4}, maxd = {2, 3, 4, 5}, more = {3, 4, 6, 8}, stop = {3, 4, 6, 8}
}
local budget, check = 12, 3
local dataset = ezr.Tbl(ezr.csv(data_path))

-- Split by ID so repeated records cannot cross partitions.
local groups, ids = {}, {}
for _, row in ipairs(dataset.rows) do
  local id = row[1]
  if not groups[id] then
    ids[#ids + 1], groups[id] = id, {}
  end
  table.insert(groups[id], row)
end
math.randomseed(491)
local calibration, tuning, evaluation = {}, {}, {}
for index, id in ipairs(ezr.shuffle(ids)) do
  local partition = index <= 45 and calibration or index <= 69 and tuning or evaluation
  for _, row in ipairs(groups[id]) do table.insert(partition, row) end
end
local reference = dataset:clone(calibration)
local function median(values)
  table.sort(values)
  return (values[(#values + 1) // 2] + values[(#values + 2) // 2]) / 2
end

-- Simulate a proposal by taking the median outcomes of its five closest
-- calibration projects. The callback receives only the proposal predictors.
local function simulate(features)
  local distances = {}
  for index, row in ipairs(calibration) do
    local mismatch, known = 0, 0
    for j, column in ipairs(reference.cols.x) do
      local a, b = features[j], row[column.at]
      if a ~= "?" and b ~= "?" then
        known = known + 1
        if a ~= b then mismatch = mismatch + 1 end
      end
    end
    distances[index] = known == 0 and 1 or mismatch / known
  end
  local ranked = {}
  for index in ipairs(calibration) do ranked[index] = index end
  table.sort(ranked, function(a, b)
    if distances[a] == distances[b] then return a < b end
    return distances[a] < distances[b]
  end)
  local goals = {}
  for j, column in ipairs(reference.cols.y) do
    local values = {}
    for k = 1, 5 do values[k] = calibration[ranked[k]][column.at] end
    goals[j] = median(values)
  end
  return goals
end

local function run(config, proposals, seed)
  for _, name in ipairs(options) do ezr.the[name] = config[name] end
  math.randomseed(seed)
  local pool, actual = reference:clone(), {}
  local calls = 0
  pool.model = function(features)
    calls = calls + 1
    return simulate(features)
  end
  for _, row in ipairs(proposals) do
    local proposal = {table.unpack(row)}
    for _, column in ipairs(pool.cols.y) do proposal[column.at] = "?" end
    pool:add(proposal)
    actual[proposal] = row
  end
  local rows = ezr.shuffle(pool.rows)
  local train, test = {}, {}
  local train_ids = {}
  for _, row in ipairs(rows) do
    if #train < #rows // 2 then train_ids[row[1]] = true end
    local target = train_ids[row[1]] and train or test
    target[#target + 1] = row
  end
  local sampled = pool:clone(train):acquirer(budget - check)
  assert(#sampled > 0, "acquirer returned no proposals")
  local labeled = pool:clone(sampled)
  local tree, cluster = ezr.Tree(labeled, sampled), ezr.Node(labeled, sampled)
  local ranked = ezr.keysort(test, function(row)
    local group = cluster:leaf(row).here.rows
    local total = 0
    for _, other in ipairs(group) do total = total + labeled:disty(other) end
    return (tree:leaf(labeled, row) + total / #group) / 2
  end)
  local winner = ezr.keysort(ezr.slice(ranked, 1, check), pool:Y())[1]
  assert(calls <= budget, "oracle call budget exceeded")
  -- Evaluate only after selection. Fix p so all settings use the same metric.
  ezr.the.p = 2
  local best = math.huge
  for _, row in ipairs(test) do best = math.min(best, reference:disty(actual[row])) end
  return reference:disty(actual[winner]) - best, calls
end

local function write_row(out, row)
  out:write(table.concat(row, ","), "\n")
end

math.randomseed(492)
local configs, seen = {}, {}
while #configs < 64 do
  local config, values = {}, {}
  for j, name in ipairs(options) do
    local choices = ranges[name]
    config[name] = choices[math.random(#choices)]
    values[j] = config[name]
  end
  local signature = table.concat(values, ",")
  if not seen[signature] then
    seen[signature] = true
    configs[#configs + 1] = config
  end
end

local out = assert(io.open(tuning_path, "w"))
write_row(out, {"Few", "P", "Keepf", "Leaf", "Maxd", "More", "Stop", "Regret-", "Labels-"})
for _, config in ipairs(configs) do
  local total_regret, total_calls = 0, 0
  for seed = 1001, 1010 do
    local regret, calls = run(config, tuning, seed)
    total_regret, total_calls = total_regret + regret, total_calls + calls
  end
  local row = {}
  for _, name in ipairs(options) do row[#row + 1] = config[name] end
  row[#row + 1], row[#row + 2] = total_regret / 10, total_calls / 10
  write_row(out, row)
end
out:close()

ezr.the.p = 2
local tuning_table = ezr.Tbl(ezr.csv(tuning_path))
local best = ezr.keysort(tuning_table.rows, tuning_table:Y())[1]
local tuned = {}
for j, name in ipairs(options) do tuned[name] = best[j] end

out = assert(io.open(evaluation_path, "w"))
write_row(out, {"variant", "seed", "regret", "labels"})
local baseline_regret, tuned_regret = {}, {}
for seed = 2001, 2010 do
  local regret, calls = run(defaults, evaluation, seed)
  baseline_regret[#baseline_regret + 1] = regret
  write_row(out, {"default", seed, regret, calls})
  regret, calls = run(tuned, evaluation, seed)
  tuned_regret[#tuned_regret + 1] = regret
  write_row(out, {"tuned", seed, regret, calls})
end
out:close()
table.sort(baseline_regret)
table.sort(tuned_regret)
print("tuned", table.concat(best, ","))
print("median regret", median(baseline_regret), median(tuned_regret),
      "same", ezr.same(baseline_regret, tuned_regret))
