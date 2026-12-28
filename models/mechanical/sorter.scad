// Y and Z offsets in mm. Regenerate from models/design.py to change dimensions.
gantry_y = 0; // [-108:108]
extension = 0; // [0:36]
show_carrier = true;
carrier_x = 116; // [0:240]
$fn=48;
module cell() {
  // near_side
  color("#bad0d5") translate([120.0,-42,45]) cube([306, 6, 26],center=true);
  // near_inlay
  color("#52737d") translate([120.0,-45.3,45]) cube([295, 0.6, 5],center=true);
  // near_foot_0
  color("#31464d") translate([0,-42,2]) cube([28, 15, 4],center=true);
  // near_leg_0
  color("#dbe8ec") translate([0,-42,18]) cube([18, 10, 28],center=true);
  // near_foot_1
  color("#31464d") translate([240,-42,2]) cube([28, 15, 4],center=true);
  // near_leg_1
  color("#dbe8ec") translate([240,-42,18]) cube([18, 10, 28],center=true);
  // far_side
  color("#bad0d5") translate([120.0,42,45]) cube([306, 6, 26],center=true);
  // far_inlay
  color("#52737d") translate([120.0,45.3,45]) cube([295, 0.6, 5],center=true);
  // far_foot_0
  color("#31464d") translate([0,42,2]) cube([28, 15, 4],center=true);
  // far_leg_0
  color("#dbe8ec") translate([0,42,18]) cube([18, 10, 28],center=true);
  // far_foot_1
  color("#31464d") translate([240,42,2]) cube([28, 15, 4],center=true);
  // far_leg_1
  color("#dbe8ec") translate([240,42,18]) cube([18, 10, 28],center=true);
  // tail_pulley
  color("#87a4ad") translate([-16,0,45]) rotate([90,0,0]) cylinder(d=24,h=78,center=true);
  // tail_axle_-1
  color("#52737d") translate([-16,-47,45]) rotate([90,0,0]) cylinder(d=12,h=4,center=true);
  // tail_axle_1
  color("#52737d") translate([-16,47,45]) rotate([90,0,0]) cylinder(d=12,h=4,center=true);
  // head_pulley
  color("#87a4ad") translate([256,0,45]) rotate([90,0,0]) cylinder(d=24,h=78,center=true);
  // head_axle_-1
  color("#52737d") translate([256,-47,45]) rotate([90,0,0]) cylinder(d=12,h=4,center=true);
  // head_axle_1
  color("#52737d") translate([256,47,45]) rotate([90,0,0]) cylinder(d=12,h=4,center=true);
  // top_belt
  color("#435864") translate([120.0,0,58.5]) cube([274, 76, 3],center=true);
  // return_belt
  color("#435864") translate([120.0,0,31.5]) cube([274, 76, 3],center=true);
  // guide_-1
  color("#dbe8ec") translate([120.0,-32,63]) cube([280, 3, 6],center=true);
  // guide_1
  color("#dbe8ec") translate([120.0,32,63]) cube([280, 3, 6],center=true);
  // drive_housing
  color("#177385") translate([-16,-68,45]) cube([34, 38, 36],center=true);
  // drive_end
  color("#233f4b") translate([-16,-89,45]) cube([29, 4, 31],center=true);
  // cooling_rib_0
  color("#bad0d5") translate([-16,-54,64]) cube([26, 2, 2],center=true);
  // cooling_rib_1
  color("#bad0d5") translate([-16,-60,64]) cube([26, 2, 2],center=true);
  // cooling_rib_2
  color("#bad0d5") translate([-16,-66,64]) cube([26, 2, 2],center=true);
  // cooling_rib_3
  color("#bad0d5") translate([-16,-72,64]) cube([26, 2, 2],center=true);
  // cooling_rib_4
  color("#bad0d5") translate([-16,-78,64]) cube([26, 2, 2],center=true);
  // positive_stop
  color("#e6ac51") translate([257,0,65]) cube([4, 42, 10],center=true);
  // eye_-1
  color("#233f4b") translate([236,-42,67]) cube([13, 8, 18],center=true);
  // eye_lens_-1
  color("#e6ac51") translate([236,-37,68]) cube([7, 2, 7],center=true);
  // eye_1
  color("#233f4b") translate([236,42,67]) cube([13, 8, 18],center=true);
  // eye_lens_1
  color("#e6ac51") translate([236,37,68]) cube([7, 2, 7],center=true);
  // nest_switch
  color("#177385") translate([263,0,63]) cube([8, 14, 10],center=true);
  // camera_mast
  color("#52737d") translate([184,42,87]) cube([10, 8, 58],center=true);
  // camera_bar
  color("#dbe8ec") translate([184,22,119]) cube([10, 48, 6],center=true);
  // vision_body
  color("#177385") translate([192,4,105]) cube([24, 18, 22],center=true);
  // vision_optic
  color("#205565") translate([207,4,100]) cube([6, 12, 12],center=true);
  // good_plinth
  color("#bad0d5") translate([240,108,26]) cube([61, 62, 52],center=true);
  // good_floor
  color("#dbe8ec") translate([240,108,56]) cube([74, 74, 8],center=true);
  // good_side_-1
  color("#52737d") translate([205,108,69]) cube([4, 74, 18],center=true);
  // good_rim_-1
  color("#15796c") translate([240,73,69]) cube([66, 4, 18],center=true);
  // good_side_1
  color("#52737d") translate([275,108,69]) cube([4, 74, 18],center=true);
  // good_rim_1
  color("#15796c") translate([240,143,69]) cube([66, 4, 18],center=true);
  // good_tag
  color("#15796c") translate([209,108,37]) cube([1, 46, 11],center=true);
  // reject_plinth
  color("#bad0d5") translate([240,-108,26]) cube([61, 62, 52],center=true);
  // reject_floor
  color("#dbe8ec") translate([240,-108,56]) cube([74, 74, 8],center=true);
  // reject_side_-1
  color("#52737d") translate([205,-108,69]) cube([4, 74, 18],center=true);
  // reject_rim_-1
  color("#bf633e") translate([240,-143,69]) cube([66, 4, 18],center=true);
  // reject_side_1
  color("#52737d") translate([275,-108,69]) cube([4, 74, 18],center=true);
  // reject_rim_1
  color("#bf633e") translate([240,-73,69]) cube([66, 4, 18],center=true);
  // reject_tag
  color("#bf633e") translate([209,-108,37]) cube([1, 46, 11],center=true);
  // bridge_pad_-1
  color("#52737d") translate([278,-165,4]) cube([44, 33, 8],center=true);
  // bridge_post_-1
  color("#dbe8ec") translate([278,-165,80.0]) cube([20, 20, 144],center=true);
  // post_track_-1
  color("#52737d") translate([267.5,-165,79]) cube([1, 7, 141],center=true);
  // bridge_pad_1
  color("#52737d") translate([278,165,4]) cube([44, 33, 8],center=true);
  // bridge_post_1
  color("#dbe8ec") translate([278,165,80.0]) cube([20, 20, 144],center=true);
  // post_track_1
  color("#52737d") translate([267.5,165,79]) cube([1, 7, 141],center=true);
  // bridge
  color("#bad0d5") translate([278,0,166]) cube([25, 366, 28],center=true);
  // cross_rail_159
  color("#52737d") translate([263,0,159]) cube([5, 356, 5],center=true);
  // cross_rail_173
  color("#52737d") translate([263,0,173]) cube([5, 356, 5],center=true);
  // cross_drive
  color("#177385") translate([278,191,166]) cube([29, 16, 32],center=true);
  // y_saddle
  color("#177385") translate([256,0 + gantry_y,166]) cube([9, 46, 34],center=true);
  // lift_body
  color("#233f4b") translate([240,0 + gantry_y,166]) cube([22, 28, 46],center=true);
  // lift_cap
  color("#177385") translate([240,0 + gantry_y,192]) cube([22, 28, 6],center=true);
  // z_spindle
  color("#87a4ad") translate([240,0 + gantry_y,155 - extension]) cube([10, 12, 64],center=true);
  // wrist
  color("#177385") translate([240,0 + gantry_y,118 - extension]) cube([28, 26, 10],center=true);
  // pickup_pad
  color("#31464d") translate([240,0 + gantry_y,111.5 - extension]) cube([20, 20, 3],center=true);
}
cell();
if(show_carrier) color("#dd923f") translate([carrier_x,0,67]) cube([30,28,14],center=true);
