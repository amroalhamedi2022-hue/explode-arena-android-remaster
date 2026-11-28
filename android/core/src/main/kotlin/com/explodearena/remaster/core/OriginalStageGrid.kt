package com.explodearena.remaster.core

/** Original tile-section decoder and raw collision grid initializer; no original assets embedded. */
object OriginalStageGrid {
    class Layer(val type: Int, val width: Int, val height: Int, val pixelWidth: Int, val pixelHeight: Int,
                val offsetX: Int, val offsetY: Int, tiles: IntArray) {
        private val values = tiles.copyOf()
        init {
            require(width in 1..4096 && height in 1..4096 && width.toLong()*height <= 1_000_000)
            require(values.size == width*height && values.all { it in 0..65535 })
            require(pixelWidth in 1..width*8 && pixelHeight in 1..height*8)
        }
        fun tiles(): IntArray = values.copyOf()
        fun at(x: Int, y: Int): Int {
            val lx = x.toLong()-offsetX; val ly = y.toLong()-offsetY
            require(lx in 0L until pixelWidth.toLong() && ly in 0L until pixelHeight.toLong())
            return values[(ly.toInt()/8)*width+lx.toInt()/8]
        }
    }
    data class Grid(val width: Int, val height: Int, val flags: IntArray, val softTiles: List<IntArray>)
    fun fromLayers(layers: List<Layer>): Grid {
        val base = layers.single { it.type == 1 }
        val soft = layers.single { it.type == 2 }
        val hard = layers.single { it.type == 3 }
        val w = base.width/2; val h = base.height/2
        require(w > 0 && h > 0)
        val flags = IntArray(w*h); val tiles = ArrayList<IntArray>(w*h)
        for(y in 0 until h) for(x in 0 until w) {
            val s = intArrayOf(soft.at(16*x+4,16*y+4),soft.at(16*x+12,16*y+4),soft.at(16*x+4,16*y+12),soft.at(16*x+12,16*y+12))
            val b = intArrayOf(hard.at(16*x+4,16*y+4),hard.at(16*x+12,16*y+4),hard.at(16*x+4,16*y+12),hard.at(16*x+12,16*y+12))
            flags[y*w+x] = (if(b.any{it!=0}) 1 else 0) or (if(s.any{it!=0}) 2 else 0)
            tiles.add(s)
        }
        return Grid(w,h,flags,tiles)
    }
    /** Bounded section decode; accepts the two observed formats, with raw 16-bit tile values including bit 15. */
    fun decodeSection(bytes: ByteArray): Layer {
        require(bytes.size in 52..8_000_000)
        fun u8(p: Int): Int { require(p in bytes.indices); return bytes[p].toInt() and 255 }
        fun u16(p: Int): Int = u8(p) or (u8(p+1) shl 8)
        fun i32(p: Int): Int = u16(p) or (u16(p+2) shl 16)
        val type=i32(0); val fmt=i32(4); val w=u16(40); val h=u16(42)
        require(w in 1..4096 && h in 1..4096 && w.toLong()*h <= 1_000_000)
        val values=IntArray(w*h)
        if(fmt==1) {
            require(bytes.size>=52+values.size*2)
            for(i in values.indices) values[i]=u16(52+i*2)
        } else {
            require(fmt==8193 && bytes.size>=52+(h+1)*2)
            val base=52+(h+1)*2
            require(u16(52)==0)
            for(y in 0 until h) {
                var pos=base+2*u16(52+2*y); val end=base+2*u16(54+2*y)
                require(pos in base until end && end<=bytes.size)
                var x=0
                fun read(): Int { require(pos+2<=end); val v=u16(pos); pos+=2; return v }
                fun append(token: Int, next: ()->Int, out: MutableList<Int>, limit: Int) {
                    if(token and 32768==0) { require(out.size<limit); out.add(token); return }
                    require(token and 16384==0)
                    val n=token and 4095; val mode=(token shr 12) and 3
                    require(n>0 && n<=limit-out.size)
                    val start=if(mode==0) 0 else next()
                    val delta=when(mode){1->1;2->-1;else->0}
                    repeat(n){out.add((start+it*delta) and 65535)}
                }
                val row=ArrayList<Int>(w)
                while(row.size<w) {
                    val token=read()
                    if(token and 0xc000==0xc000) {
                        val count=(token shr 8) and 63;val repeats=token and 255
                        require(count>0 && repeats>0)
                        val nested=IntArray(count){read()};var ni=0;val pattern=ArrayList<Int>()
                        while(ni<nested.size){ val t=nested[ni++];append(t,{require(ni<nested.size);nested[ni++]},pattern,w-row.size) }
                        require(pattern.isNotEmpty() && pattern.size.toLong()*repeats<=w-row.size)
                        repeat(repeats){row.addAll(pattern)}
                    } else append(token,::read,row,w)
                }
                while(x<w) {
                    require(pos<end);val f=u8(pos++);val n=f and 127
                    require(n>0 && n<=w-x)
                    repeat(n){values[y*w+x]=row[x] or (if(f and 128!=0) 32768 else 0);x++}
                }
            }
        }
        return Layer(type,w,h,u16(44),u16(46),i32(12),i32(16),values)
    }
}
