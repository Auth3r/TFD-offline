// Client a601a30d: offline cash-shop fallback for absent reloadable offers.
// Current catalog entry 14463ba50 receives ProductData in R8 and calls
// 1446381c0 before its normal product-data path 1446390c0.
// Keep native price, ownership, sale, and purchase checks on their normal paths.
(()=>{'use strict';
const base=Process.mainModule.base;
let fallbackCount=0;
// Six platform checkout entries have no payment provider in a local world.
// Use the ordinary local purchase request; SQL resolves internal paid/free
// denominations to the account's public Caliber currency through the catalog.
Interceptor.attach(base.add(0x463ba50),{
    onEnter(args){try{
        const row=args[2];if(row.isNull())return;
        const tid=row.add(8).readS32();
        if(tid>=103400001&&tid<=103400006&&row.add(12).readU8()===1){
            row.add(12).writeU8(0);
            send({event:'shop_local_currency_product_ready',product_id:tid});
        }
    }catch(error){send({event:'shop_local_currency_product_error',error:String(error)});}}
});
Interceptor.attach(base.add(0x46381c0),{
    onLeave(result){
        if(result.toInt32()&255){result.replace(0);fallbackCount++;}
    }
});
send({event:'shop_catalog_fallback_ready',source:'client-product-table'});
rpc.exports.shopstatus=()=>({fallbackCount});
})();
