// Test-owned Clerk surface. Only the separate test Vite configuration aliases it.
const role=new URLSearchParams(location.search).get('test_role')||sessionStorage.getItem('test-role')||'client';
sessionStorage.setItem('test-role',role);
const getToken=async()=>{const response=await fetch(`http://127.0.0.1:58110/test-token/${role}`);if(!response.ok)throw new Error('Test identity unavailable');return(await response.json()).token;};
export const useAuth=()=>({isLoaded:true,isSignedIn:true,userId:`browser_${role}`,getToken});
export const useUser=()=>({user:{firstName:role,fullName:`Browser ${role}`,primaryEmailAddress:{emailAddress:`${role}@example.invalid`},hasImage:false}});
export const useClerk=()=>({signOut:async()=>{}});
export const ClerkProvider=({children})=>children;
export const AuthenticateWithRedirectCallback=()=>null;
export const SignIn=()=>null;
export const SignUp=()=>null;
