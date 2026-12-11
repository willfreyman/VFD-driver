from machine import Pin
from time import sleep_us, sleep_ms
import _thread

#display control commands
CMD_DISPLAY_LENGTH = 0xE0
CMD_BRIGHTNESS     = 0xE4
CMD_DISPLAY_ON     = 0xE8 # allows pixels to turn on 
CMD_DISPLAY_OFF    = 0xEA # forces all pixels to turn off, without losing RAM
CMD_NORMAL_MODE    = 0xEC
CMD_STANDBY        = 0xED # Sleep mode whlile retaining RAM contents
CMD_ALL_ON         = 0xE9 # all pixels on for testing

#memory commands
CMD_DCRAM_WRITE    = 0x20 # stores what char goes in each spot
CMD_CGRAM_WRITE    = 0x40 # ram for custom storage
CMD_ADRAM_WRITE    = 0x60 # extra display segments, decimals, etc
CMD_URAM_WRITE     = 0x80 # manually pull up electrodes

#display specifications
DISPLAY_DIGITS     = 6
CHAR_WIDTH         = 5
CHAR_HEIGHT        = 7
MAX_BRIGHTNESS     = 240
MIN_BRIGHTNESS     = 0

#character codes
CHAR_SPACE         = 0x20
CUSTOM_CHAR_START  = 0x00
CUSTOM_CHAR_COUNT  = 8

#communication specifications
BITS_PER_BYTE      = 8
CLOCK_DELAY_US     = 10
CS_DELAY_US        = 10
STARTUP_DELAY_MS   = 500

class VFD:
    def __init__(self, cs=4, din=5, clk=6, digits=6):
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.din = Pin(din, Pin.OUT, value=0)
        self.clk = Pin(clk, Pin.OUT, value=1)
        self.digits = digits
        self.framebuffer = [[0] * (digits * CHAR_WIDTH) for _ in range(CHAR_HEIGHT)]
        self._scrolling = False
        self._threadRunning = False
        
        
        sleep_ms(STARTUP_DELAY_MS)
        
        self.command(CMD_DISPLAY_LENGTH, self.digits-1) #wants the number of digits -1
        self.brightness(128) # enable to half brightness
        self.displayOn()
        self.clear()
        
    def sendByte(self, data):
        if data >= 0 and data <= 255:
            
            for i in range(BITS_PER_BYTE):
                bit = data >> i
                bit = bit & 0b00000001
                
                #pull clock low
                #set din to the bit you want to transmit
                #wait 10 microseconds
                #pull clock high
                #wait 10 microseconds
                self.clk.value(0)
                self.din.value(bit)
                sleep_us(CLOCK_DELAY_US)
                self.clk.value(1)
                sleep_us(CLOCK_DELAY_US)
        else:
            raise ValueError("Byte must be between 0 and 255")
            
    def command(self, command, argument=None):
        self.cs.value(0)
        sleep_us(CS_DELAY_US)
        self.sendByte(command)
        
        # allow for non argument commands, single byte and multi byte commands.
        # all in one cs pulse
        if argument is not None: 
            if isinstance(argument, int):
                self.sendByte(argument)
            else:
                for byte in argument:
                    self.sendByte(byte)
                    
        sleep_us(CS_DELAY_US)
        self.cs.value(1)
            
            
    def text(self, text):
        # the vfd is actually evil and out to get me believe it or not
        # the rightmost display block is 0x20, (32), and the leftmost block is 0x25, (37)
        # so must place the letters in reverse order
        
        start = CMD_DCRAM_WRITE + self.digits - 1
        count = 0
        
        
        
        #make the text digits number of chars
        while len(text) < self.digits:
            text += " "
        
        text = text[:self.digits]
        
        for i in range(start, CMD_DCRAM_WRITE -1, -1): 
            self.command(i, ord(text[count]))
            count += 1
        
    def scroll(self, text, speed=500): # speed in ms, how fast letters scroll.
        if len(text) <= self.digits:
            self.text(text)
        else:
            text = " " * self.digits + text # make it arrive from off view
            for i in range(len(text)-self.digits+1):
                self.text(text[i:])
                sleep_ms(speed)
                
    def scrollInf(self, text, speed=500):
        text = " " * self.digits + text + " " * self.digits

        try:
            while self._scrolling:
                for i in range(len(text) - self.digits):
                    if not self._scrolling:
                        return

                    self.text(text[i:i + self.digits])
                    sleep_ms(speed)

        finally:
            self._scrolling = False
            self._threadRunning = False
            
    def startScroll(self, text, speed=500):
        if self._threadRunning:
            self.stopScroll()

        self._scrolling = True
        self._threadRunning = True

        try:
            _thread.start_new_thread(self.scrollInf, (text, speed))
        except Exception:
            self._scrolling = False
            self._threadRunning = False
            raise
    def stopScroll(self):
        self._scrolling = False

        while self._threadRunning:
            sleep_ms(10)
        
    
    def brightness(self, value):
        value = max(MIN_BRIGHTNESS, min(MAX_BRIGHTNESS, value))
        self.command(CMD_BRIGHTNESS, value)   
    
    def displayOn(self): #enable display
        self.command(CMD_DISPLAY_ON)
        
    def displayOff(self): #disable display
        self.command(CMD_DISPLAY_OFF)
    
    def clear(self):
        self.text(" " * self.digits)

    def standby(self):
        self.command(CMD_STANDBY)
    
    def char(self, position, char):
        if not 0 <= position < self.digits:
            raise ValueError("Invalid display position")

        if isinstance(char, str) and len(char) == 1:
            char = ord(char)

        if isinstance(char, int) and 0 <= char <= 255:
            address = CMD_DCRAM_WRITE + self.digits - 1 - position
            self.command(address, char)
        else:
            raise ValueError("Invalid character")
        
    def allOn(self):
        self.command(CMD_ALL_ON)

            
    def defineChar(self, index, bitmap):  #save custom char to internal RAM-- different from ROM, char will be lost on boot.
        if 0 <= index < CUSTOM_CHAR_COUNT and len(bitmap) == CHAR_WIDTH:
            self.command(CMD_CGRAM_WRITE + index, bitmap)#saves to one of slots
            #important, I didnt realize this, the board will always attempt to display the char in memory,
            #that means if you defineChar at slot 0, with whatever data, then char that data,
            #if you later change what is stored at slot 0, calling char again is not needed, the display auto pulls from RAM
        else:
            raise ValueError("Invalid custom char index or bitmap")
            
    def pixel(self, x,y,state):
        if not (0 <= x < self.digits * CHAR_WIDTH and 0 <= y < CHAR_HEIGHT):
            raise ValueError("Pixel out of range")
        self.framebuffer[y][x] = 1 if state else 0
        
    def show(self):
        
        
        for i in range(self.digits):
            bitmap = []
            startX = i * CHAR_WIDTH
            
            for x in range(CHAR_WIDTH):
                bits = 0
                for y in range(CHAR_HEIGHT):
                    bits = (bits << 1) | self.framebuffer[y][startX + x]
                bitmap.append(bits)
            self.defineChar(i, bitmap)
            self.char(i,i)
        
        


