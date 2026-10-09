// Test transport only. It signs a fixture callback; backend still verifies HMAC
// and authenticated provider capture. No test code is imported by production.
export function installCheckoutFixture() {
  window.Razorpay=class {
    constructor(options){this.options=options;}
    on(){}
    async open(){
      const order=this.options.order_id,payment=`pay_${order}`;
      const key=await crypto.subtle.importKey('raw',new TextEncoder().encode('browser-test-secret'),{name:'HMAC',hash:'SHA-256'},false,['sign']);
      const signature=await crypto.subtle.sign('HMAC',key,new TextEncoder().encode(`${order}|${payment}`));
      await this.options.handler({razorpay_order_id:order,razorpay_payment_id:payment,razorpay_signature:Array.from(new Uint8Array(signature)).map(b=>b.toString(16).padStart(2,'0')).join('')});
    }
  };
}
