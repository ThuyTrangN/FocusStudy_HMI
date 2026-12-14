import test from "node:test";
import assert from "node:assert/strict";
import { signalLabel, modelLabel, modelDetail, resultLabel, resultReasons } from "./cameraUi.js";
test("camera, model, saved calibration and current signal remain separate",()=>{
  assert.equal(modelLabel({ready:true}),"Sẵn sàng");assert.equal(resultLabel(null),"Chưa thực hiện");assert.equal(resultLabel({status:"valid"}),"Đã đạt");
  const state={camera:true,connected:true,signal:{head:{valid:true,calibrated:true,reasons:[]},gaze:{valid:false,calibrated:false,reasons:["eyes_unavailable"]}}};
  assert.equal(signalLabel("head",state),"Đang dùng được");assert.equal(signalLabel("gaze",state),"Chưa thấy rõ mắt");assert.equal(signalLabel("head",{...state,camera:false}),"Camera đang tắt");
  assert.equal(signalLabel("head",{...state,signal:{head:{valid:true,calibrated:true,reasons:["stale"]}}}),"Dữ liệu cũ — chờ tín hiệu mới");
});
test("unknown model and calibration diagnostics never expose backend paths",()=>{
  assert.equal(modelDetail({ready:false,reason:"asset_missing: D:/private/model"}),"Chưa có tệp mô hình.");
  assert.equal(resultReasons({reasons:["D:/private/model"]}),"Mẫu chưa đáp ứng kiểm tra của máy chủ");
});

test("gaze failure identifies only known edges and gives retry instructions",()=>{
  const value=resultReasons({reasons:["screen_edges_not_separated"],quality:{failed_edges:["left","down","/private/path"]}});
  assert.match(value,/trái, dưới/);assert.ok(!value.includes("/private/path"));
  assert.match(resultReasons({reasons:["verification_target_missed"]}),/chấm kiểm tra/);
});
