let cb=null;const U=()=>{try{return JSON.parse(localStorage.getItem('mockuser'))}catch(e){return null}};export const getAuth=()=>({});
export const onAuthStateChanged=(a,f)=>{cb=f;setTimeout(()=>f(U()),10)};
export const signInWithEmailAndPassword=async(a,e,p)=>{const user={uid:e[0].toUpperCase(),email:e};localStorage.setItem('mockuser',JSON.stringify(user));cb(user)};
export const signOut=async()=>{localStorage.removeItem('mockuser')};export const sendPasswordResetEmail=async()=>{};
export const createUserWithEmailAndPassword=async(a,e,p)=>{const user={uid:'N'+e[0].toUpperCase(),email:e};localStorage.setItem('mockuser',JSON.stringify(user));cb(user);return{user}};
export const deleteUser=async u=>{localStorage.removeItem('mockuser')};
