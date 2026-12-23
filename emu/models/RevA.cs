using System;
using System.IO;
using System.Collections.Generic;
using Antmicro.Renode.Core;
using Antmicro.Renode.Time;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.UART;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    [AllowedTranslations(AllowedTranslation.WordToDoubleWord | AllowedTranslation.ByteToDoubleWord)]
    public class RevA : IDoubleWordPeripheral
    {
        public RevA(IMachine machine)
        {
            this.machine = machine;
            conversion = machine.ObtainManagedThread(ConvertSample, TimeInterval.FromMicroseconds(21), "ADC1", this);
            dataReady = machine.ObtainManagedThread(Pulse, 200, "ICM", this);
            Reset();
        }

        public GPIO DmaIrq { get; } = new GPIO();
        public GPIO Int1 { get; } = new GPIO();

        public void Reset()
        {
            conversion.Stop();
            dataReady.Stop();
            regs.Clear();
            regs[Adc] = 0;
            regs[Rcc] = 0x83;
            regs[0x40022000] = 0x30;
            regs[Can + 8] = 7 << 26;
            regs[Spi + 8] = 2;
            Int1.Set();
            ResetImu();
        }

        public void Open(string path)
        {
            log = new StreamWriter(path);
        }

        public void Close()
        {
            log.Close();
            radio.Close();
        }

        // An HC-05 on USART2. With the button held at power-on it takes AT commands at 38400 baud.
        public void Bluetooth(IUART uart, int rate, bool button, string talk, string heard)
        {
            var bus = machine.SystemBus;
            port = uart;
            command = button ? "" : null;
            wire = button ? 38400 : rate;
            radio = new FileStream(heard, FileMode.Create);
            air = machine.ObtainManagedThread(Deliver, TimeInterval.FromMicroseconds((ulong)(10000000 / wire)), "HC-05", this);
            uart.CharReceived += Hear;
            // I add the framing error flag, which the UART model lacks, for the character that is read next.
            bus.SetHookAfterPeripheralRead<ushort>((IBusPeripheral)uart, (v, o) =>
            {
                if(o == 0 && errors.Count > 0 && errors.Peek()) return (ushort)(v | 2);
                if(o == 4 && errors.Count > 0) errors.Dequeue();
                return v;
            });
            foreach(var line in File.ReadAllLines(talk))
            {
                var part = line.Split(' ');
                machine.ScheduleAction(TimeInterval.FromMicroseconds(ulong.Parse(part[0])),
                                       _ => Say(Convert.FromHexString(part[1])));
            }
        }

        private void Say(byte[] data)
        {
            foreach(var c in data) outbox.Enqueue(c);
            air.Start();
        }

        private bool SameRate => Math.Abs(cartBaud - wire) < wire / 30;

        private void Deliver()
        {
            if(outbox.Count == 0)
            {
                air.Stop();
                return;
            }
            var c = outbox.Dequeue();
            if((uartControl & 0x2004) != 0x2004) return;
            // At another rate the cart sees one bad character per character time of the slower side.
            if(!SameRate && ++skipped * cartBaud < wire) return;
            skipped = 0;
            errors.Enqueue(!SameRate);
            port.WriteChar(SameRate ? c : (byte)0);
        }

        private void Hear(byte c)
        {
            if(!SameRate) return;
            radio.WriteByte(c);
            if(command == null) return;
            command += (char)c;
            if(!command.EndsWith("\r\n")) return;
            var reply = ++commands == 1 ? "ERROR:(0)\r\n" : command == "AT+UART?\r\n" ? "+UART:9600,0,0\r\nOK\r\n" : "OK\r\n";
            command = "";
            machine.ScheduleAction(TimeInterval.FromMicroseconds(5000),
                                   _ => Say(System.Text.Encoding.ASCII.GetBytes(reply)));
        }

        public void Watch(IBusPeripheral device, long address)
        {
            var bus = machine.SystemBus;
            if(address >= 0x40010800 && address <= 0x40011000)
            {
                var port = (address - 0x40010800) / 1024;
                // I preserve preloaded selects and pull bits and loop SDA back on an empty bus.
                bus.SetHookAfterPeripheralRead<uint>(device, (v, o) =>
                    o == 12 ? latch[port] : o == 8 && port == 1 ? (v & ~2048u) | (latch[1] & 2048) : v);
            }
            if(address == Dma)
                bus.SetHookAfterPeripheralRead<uint>(device, (v, o) =>
                    o == 0 ? (v & ~15u) | Get(Dma) : o == 12 ? remaining : o == 0x84 ? Unsent : v);
            bus.SetHookBeforePeripheralWrite<uint>(device, (v, o) => { Record(address + o, v); return v; });
            bus.SetHookBeforePeripheralWrite<ushort>(device, (v, o) => { Record(address + o, v); return v; });
            bus.SetHookBeforePeripheralWrite<byte>(device, (v, o) => { Record(address + o, v); return v; });
        }

        public void Mark(long address, uint mask)
        {
            log.WriteLine("mask " + address + " " + mask);
        }

        public void MpuAttempt()
        {
            log.WriteLine("mpu");
        }

        public void Handler(int irq)
        {
            log.WriteLine("irq " + irq + " " + machine.SystemBus.ReadDoubleWord(0x40020000));
        }

        private void Record(long addr, uint v)
        {
            log.WriteLine(addr + " " + v);
            if(addr == Uart2 + 8) cartBaud = v == 0 ? 0 : (int)(36000000 / v);
            if(addr == Uart2 + 12) uartControl = v;
            if(addr == Dma + 0x84)
            {
                sending = v;
                sendStart = Us;
            }
            if(addr >= Dma && addr < Dma + 24)
            {
                regs[addr] = v;
                if(addr == Dma + 12) remaining = v;
                if(addr == Dma + 4)
                {
                    regs[Dma] = (v & 1) != 0 ? 0 : Get(Dma) & ~v;
                    if(Get(Dma) <= 1) regs[Dma] = 0;
                    DmaIrq.Set((Get(Dma) & Get(Dma + 8) & 6) != 0);
                }
            }
            if(addr >= 0x40010800 && addr < 0x40011400)
            {
                var port = (addr - 0x40010800) / 1024;
                var old = latch[port];
                switch(addr % 1024)
                {
                    case 12: latch[port] = v; break;
                    case 16: latch[port] = (old & ~(v >> 16)) | (v & 65535); break;
                    case 20: latch[port] &= ~v; break;
                }
                if(port == 2 && ((old ^ latch[2]) & 8192) != 0)
                    SelectFlash((latch[2] & 8192) == 0);
                if(port == 0 && ((old ^ latch[0]) & 1024) != 0)
                {
                    imuSelected = (latch[0] & 1024) == 0;
                    imuCommand = -1;
                }
            }
        }

        // The stock DMA model hands the whole block over at once. I count channel 7 down at the baud rate.
        private uint Unsent => (uint)Math.Max(0, sending - (double)(Us - sendStart) * cartBaud / 10000000);

        private uint Get(long addr) => regs.TryGetValue(addr, out var v) ? v : 0;
        private ulong Us => (ulong)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;

        public uint ReadDoubleWord(long addr)
        {
            var v = Get(addr);
            switch(addr)
            {
                case Rcc: return (v & ~0x02020002u) | ((v & 0x01010001) << 1);
                case Rcc + 4: return (v & ~12u) | ((v & 3) << 2);
                case Dwt + 4: return (uint)(machine.ElapsedVirtualTime.TimeElapsed.TotalNanoseconds * 72 / 1000) - origin;
                case Adc + 0x4c: regs[Adc] &= ~2u; break;
                case Spi + 12: regs[Spi + 8] = 2; break;
            }
            return v;
        }

        public void WriteDoubleWord(long addr, uint v)
        {
            if(addr != Spi + 12) Record(addr, v);
            if(addr == Can + 8)
            {
                regs[addr] &= ~(v | (v << 1));
                return;
            }
            regs[addr] = v;
            switch(addr)
            {
                case Dwt + 4:
                    origin += ReadDoubleWord(addr) - v;
                    break;
                case Adc + 8:
                    regs[addr] &= ~0x40000cu;
                    if((v & 1) == 0) conversion.Stop();
                    if((v & 0x500001) == 0x500001)
                    {
                        rank = 0;
                        if((v & 2) != 0) conversion.Start();
                        else ConvertSample();
                    }
                    break;
                case Spi + 12:
                    if((Get(Spi) & 64) == 0) break;
                    regs[addr] = flashSelected ? Flash((byte)v) : imuSelected ? Imu((byte)v) : 255u;
                    regs[Spi + 8] = 3;
                    break;
                case Can:
                    regs[Can + 4] = v & 3;
                    break;
                case Can + 0x180:
                case Can + 0x190:
                case Can + 0x1a0:
                    if((v & 1) == 0) break;
                    log.WriteLine($"can {v >> 21} {Get(addr+4)} {Get(addr+8)} {Get(addr+12)}");
                    regs[Can + 8] |= 3u << (int)((addr - Can - 0x180) / 2);
                    regs[addr] &= ~1u;
                    break;
            }
        }

        public void Input(int channel, int code)
        {
            codes[channel] = (uint)code;
        }

        private void ConvertSample()
        {
            var channel = (Get(Adc + 0x34 - rank / 6 * 4) >> (rank % 6 * 5)) & 31;
            regs[Adc + 0x4c] = codes[channel];
            regs[Adc] |= 2;
            if(++rank > ((Get(Adc + 0x2c) >> 20) & 15) || (Get(Adc + 4) & 256) == 0) rank = 0;
            // I handle F1 circular half-word transfers here because the G0 model repeats HTIF.
            var control = Get(Dma + 8);
            if((Get(Adc + 8) & 256) == 0 || (control & 0xff1) != 0x5a1 ||
               Get(Dma + 16) != Adc + 0x4c || remaining == 0) return;
            var length = Get(Dma + 12);
            machine.SystemBus.WriteWord(Get(Dma + 20) + 2 * (length - remaining), (ushort)ReadDoubleWord(Adc + 0x4c));
            if(--remaining == length / 2 || remaining == 0)
            {
                regs[Dma] = Get(Dma) | (remaining == 0 ? 3u : 5u);
                if(remaining == 0) remaining = length;
                DmaIrq.Set((Get(Dma) & control & 6) != 0);
            }
        }

        private void ResetImu()
        {
            Array.Clear(imu, 0, imu.Length);
            imu[0x75] = 0x47;
            imu[0x2d] = 0x10;
            imu[0x23] = 0x40; // I hold Z at +1 g.
            dataReady.Stop();
        }

        private void Pulse()
        {
            imu[0x2d] |= 8;
            Int1.Unset();
            machine.ScheduleAction(TimeInterval.FromMicroseconds(100), _ => Int1.Set());
        }

        private uint Imu(byte v)
        {
            if(imuCommand < 0)
            {
                imuCommand = v;
                return 0;
            }
            int reg = imuCommand++ & 127;
            if((imuCommand - 1 & 128) != 0)
            {
                var result = imu[reg];
                if(reg == 0x2d)
                {
                    if(result == 8) log.WriteLine("sample");
                    imu[reg] = 0;
                }
                return result;
            }
            imu[reg] = v;
            if(reg == 0x11 && v == 1) ResetImu();
            if(reg == 0x65 && (v & 8) != 0 && imu[0x4e] == 15) dataReady.Start();
            return 0;
        }

        private void SelectFlash(bool selected)
        {
            flashSelected = selected;
            if(selected)
            {
                count = address = 0;
                op = 0;
            }
            else if(Us >= busyUntil)
            {
                if(op == 6) wel = true;
                if(wel && ((op == 2 && count > 4) || (op == 32 && count == 4)))
                {
                    if(op == 32) Array.Clear(storage, address & ~4095, 4096);
                    busyUntil = Us + (op == 32 ? 45000UL : 700UL);
                    wel = false;
                    log.WriteLine("flash " + op);
                }
            }
        }

        private uint Flash(byte v)
        {
            int i = count++;
            if(i == 0) op = v;
            else if(op == 5) return (Us < busyUntil ? 1u : 0u) | (wel ? 2u : 0u);
            else if(Us >= busyUntil)
            {
                if(op == 0x9f && i <= 3) return (0x1740efu >> (8 * (i - 1))) & 255;
                if(i <= 3) address = ((address << 8) | v) & 0x7fffff;
                // I store inverted bits so zero-filled memory starts erased.
                else if(op == 3) return (byte)~storage[address++ & 0x7fffff];
                else if(op == 2 && wel)
                {
                    storage[address] |= (byte)~v;
                    address = (address & ~255) | ((address + 1) & 255);
                }
            }
            return 255;
        }

        private const long Dma = 0x40020000, Rcc = 0x40021000, Dwt = 0xe0001000, Adc = 0x40012400,
                           Spi = 0x40013000, Can = 0x40006400, Uart2 = 0x40004400;
        private readonly IMachine machine;
        private readonly IManagedThread conversion, dataReady;
        private readonly Dictionary<long, uint> regs = new Dictionary<long, uint>();
        private readonly uint[] codes = new uint[32], latch = new uint[3];
        private readonly byte[] imu = new byte[128], storage = new byte[1 << 23];
        private StreamWriter log;
        private uint origin, remaining;
        private int rank, imuCommand, count, address, op;
        private bool imuSelected, flashSelected, wel;
        private ulong busyUntil, sendStart;
        private readonly Queue<byte> outbox = new Queue<byte>();
        private readonly Queue<bool> errors = new Queue<bool>();
        private IUART port;
        private IManagedThread air;
        private FileStream radio;
        private string command;
        private int wire, cartBaud, skipped, commands;
        private uint uartControl, sending;
    }
}
