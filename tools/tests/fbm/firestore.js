export const getFirestore=()=>({});export const doc=(f,c,id)=>({id});export const collection=()=>({});
export const getDoc=async r=>{const v=JSON.parse(await window.__fsGet(r.id));return{exists:()=>!!v,data:()=>v}};
export const setDoc=async(r,o,opt)=>{await window.__fsSet(r.id,JSON.stringify(o))};
export const getDocs=async()=>{const all=JSON.parse(await window.__fsAll());return{docs:Object.entries(all).map(([id,v])=>({id,data:()=>v}))}};
