package com.globalstocksimulator.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey
import com.google.gson.JsonObject
import kotlinx.coroutines.launch
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.*

private val Navy=Color(0xFF071827); private val Panel=Color(0xFF10283A); private val Cyan=Color(0xFF42D6C5); private val Muted=Color(0xFF91A8B8)
class MainActivity:ComponentActivity(){
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  val master=MasterKey.Builder(this).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
  val prefs=EncryptedSharedPreferences.create(this,"gss_secure",master,EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM)
  setContent { MaterialTheme(colorScheme=darkColorScheme(primary=Cyan,background=Navy,surface=Panel)){ NativeApp(prefs) } }
 }
}
interface GssApi {
 @POST("auth/login") suspend fun login(@Body body:JsonObject):JsonObject
 @POST("auth/register") suspend fun register(@Body body:JsonObject):JsonObject
 @GET("markets/quotes") suspend fun quotes(@Header("Authorization") auth:String):JsonObject
 @GET("markets/instruments") suspend fun instruments(@Header("Authorization") auth:String):JsonObject
 @GET("markets/candles") suspend fun candles(@Header("Authorization") auth:String,@Query("symbol") symbol:String,@Query("interval") interval:String):JsonObject
 @GET("news/articles") suspend fun news(@Header("Authorization") auth:String):JsonObject
 @GET("news/article/{id}") suspend fun article(@Header("Authorization") auth:String,@Path("id") id:Int):JsonObject
 @GET("trading/portfolio") suspend fun portfolio(@Header("Authorization") auth:String):JsonObject
 @GET("trading/orders") suspend fun orders(@Header("Authorization") auth:String):JsonObject
 @POST("trading/orders") suspend fun placeOrder(@Header("Authorization") auth:String,@Body body:JsonObject):JsonObject
 @GET("me") suspend fun me(@Header("Authorization") auth:String):JsonObject
}
@Composable private fun NativeApp(prefs:android.content.SharedPreferences){
 var base by remember { mutableStateOf(prefs.getString("server","https://global-stock-simulator.onrender.com")!!) }
 var email by remember { mutableStateOf("") }; var password by remember { mutableStateOf("") }
 var token by remember { mutableStateOf(prefs.getString("token","")!!) }; var register by remember { mutableStateOf(false) }
 var tab by remember { mutableStateOf("行情") }; var result by remember { mutableStateOf("登录后加载真实服务端数据") }; var error by remember { mutableStateOf("") }
 val scope= rememberCoroutineScope(); val api= remember(base){Retrofit.Builder().baseUrl(base.trimEnd('/')+"/").addConverterFactory(GsonConverterFactory.create()).build().create(GssApi::class.java)}
 val tabs=listOf("行情","自选","资讯","交易","我的")
 LaunchedEffect(token,tab){ if(token.isNotBlank()) try { val auth="Bearer $token"; val data=when(tab){"行情","自选"->api.quotes(auth);"资讯"->api.news(auth);"交易"->api.portfolio(auth);else->api.me(auth)}; result=data.toString();error="" }catch(e:Exception){error=e.message?: "网络错误"} }
 Surface(Modifier.fillMaxSize(),color=Navy){
  if(token.isBlank()) Column(Modifier.fillMaxSize().padding(22.dp),verticalArrangement=Arrangement.Center){
   Text("GLOBAL STOCK SIMULATOR",color=Cyan,fontSize=12.sp,fontWeight=FontWeight.Bold)
   Text(if(register)"创建账户" else "欢迎回来",color=Color.White,fontSize=28.sp,fontWeight=FontWeight.Bold)
   Spacer(Modifier.height(18.dp))
   OutlinedTextField(base,{base=it},label={Text("服务端地址")},modifier=Modifier.fillMaxWidth())
   OutlinedTextField(email,{email=it},label={Text("邮箱")},modifier=Modifier.fillMaxWidth())
   OutlinedTextField(password,{password=it},label={Text("密码")},modifier=Modifier.fillMaxWidth())
   if(error.isNotBlank()) Text(error,color=Color(0xFFFF8A80))
   Button(onClick={scope.launch{try{val body=JsonObject().apply{addProperty("email",email);addProperty("password",password)};val data=if(register)api.register(body)else api.login(body);token=data.get("access_token").asString;prefs.edit().putString("server",base).putString("token",token).apply();error=""}catch(e:Exception){error=e.message?:"登录失败"}}},modifier=Modifier.fillMaxWidth()){Text(if(register)"注册" else "登录")}
   TextButton(onClick={register=!register}){Text(if(register)"已有账号？登录" else "没有账号？注册")}
  }else Column(Modifier.fillMaxSize()){
   Column(Modifier.padding(horizontal=18.dp,vertical=16.dp)){Text("GLOBAL STOCK",color=Cyan,fontSize=12.sp,fontWeight=FontWeight.Bold);Text(tab,color=Color.White,fontSize=26.sp,fontWeight=FontWeight.Bold)}
   if(error.isNotBlank()) Text(error,color=Color(0xFFFF8A80),modifier=Modifier.padding(16.dp))
   Card(Modifier.fillMaxWidth().padding(horizontal=16.dp),colors=CardDefaults.cardColors(containerColor=Panel),shape=RoundedCornerShape(18.dp)){
    Column(Modifier.padding(16.dp)){Text("服务端返回",color=Muted,fontSize=12.sp);Spacer(Modifier.height(8.dp));Text(result.take(6000),color=Color.White,fontSize=12.sp)}
   }
   Spacer(Modifier.weight(1f))
   NavigationBar(containerColor=Panel){tabs.forEach{item->NavigationBarItem(selected=tab==item,onClick={tab=item},icon={},label={Text(item,fontSize=11.sp)})}}
  }
 }
}