// A kerb: the place where going half-way to the next ring is wrong.
import { closeup } from "./closeup.js";

const $ = (id) => document.getElementById(id);
const data = await fetch("data/kerb.json").then((r) => r.json());
const SAYS = {
  hit: "The last ring to hit the kerb already lies on the pavement, just behind the edge.",
  laser: "Half-way to the next ring. But that one lands on the pavement too, so the dots move away from the edge instead of onto it.",
};
closeup({ figure: $("kerb"), svg: $("kerb"), buttons: [...$("kerb-switch").children], picture: "data/kerb.jpg", data, phone: "0 10 170 104", moved: (at) => { $("kerb-says").textContent = SAYS[at]; } });
