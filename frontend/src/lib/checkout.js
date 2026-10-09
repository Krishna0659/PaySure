import { apiFetch } from './api';
let loading;
function loadCheckout() {
  if (window.Razorpay) return Promise.resolve();
  if (!loading) loading = new Promise((resolve,reject) => {
    const script=document.createElement('script');
    script.src='https://checkout.razorpay.com/v1/checkout.js';
    script.onload=resolve;
    script.onerror=() => { loading=null; reject(new Error('Checkout could not load. Your project has not been marked funded.')); };
    document.head.append(script);
  });
  return loading;
}
export async function checkout(invoice,getToken) {
  await loadCheckout();
  const order=await apiFetch('/payments/create-order',{getToken,method:'POST',body:{invoice_id:invoice.id,amount:String(invoice.total_amount),currency:'INR'}});
  await new Promise((resolve,reject) => {
    const payment=new window.Razorpay({key:order.razorpay_key_id,order_id:order.razorpay_order_id,amount:order.amount_paise,currency:order.currency,name:'PaySure',description:invoice.title,
      handler:async result => {
        try { await apiFetch('/payments/verify',{getToken,method:'POST',body:{razorpay_order_id:result.razorpay_order_id,razorpay_payment_id:result.razorpay_payment_id,razorpay_signature:result.razorpay_signature,payment_id:order.payment_id}}); resolve(); }
        catch(error) { reject(new Error(`Capture is not yet confirmed: ${error.message}. Check the project status before retrying.`)); }
      },modal:{ondismiss:() => reject(new Error('Checkout closed. Funding has not been confirmed.'))}});
    payment.on('payment.failed',() => reject(new Error('Payment failed. Funding has not been confirmed.')));
    payment.open();
  });
}
