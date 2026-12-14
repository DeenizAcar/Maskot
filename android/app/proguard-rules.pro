# R8 kuralları. Activity/Service/Receiver'ları manifest zaten korur; uygulama yansıma (reflection)
# ya da dış kütüphane kullanmadığı için ek "keep" kuralı gerekmiyor.
# Kaynak dosya adlarını da gizle (hata kayıtlarında "SourceFile" görünür).
-renamesourcefileattribute SourceFile
-keepattributes SourceFile,LineNumberTable
