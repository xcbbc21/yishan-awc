# Keep Kotlinx Serialization generated classes
-keepattributes *Annotation*, InnerClasses
-dontnote kotlinx.serialization.AnnotationsKt

-keepclassmembers class kotlinx.serialization.json.** {
    *** Companion;
}
-keepclasseswithmembers class kotlinx.serialization.json.** {
    kotlinx.serialization.KSerializer serializer(...);
}
-keep,includedescriptorclasses class com.yishan.awc.data.model.**$$serializer { *; }
-keepclassmembers class com.yishan.awc.data.model.** {
    *** Companion;
}
-keepclasseswithmembers class com.yishan.awc.data.model.** {
    kotlinx.serialization.KSerializer serializer(...);
}
