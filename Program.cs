using System.Diagnostics;
using System.Globalization;
using System.Threading.Tasks;

const int rowsPerScale = 400;
const int columns = 80_000;
int serialSteps = int.TryParse(Environment.GetEnvironmentVariable("PERFBENCH_SERIAL_STEPS"), out int configuredSteps)
    ? configuredSteps
    : 12_000_000;
const int repetitions = 5;

if (args.Length < 1 || !int.TryParse(args[0], out int workers) || workers < 1)
{
    Console.Error.WriteLine("Usage: PerfBench <workers> [scale]");
    return 2;
}

int scale = args.Length > 1 && int.TryParse(args[1], out int parsedScale) ? parsedScale : 1;
if (scale < 1)
{
    Console.Error.WriteLine("Scale must be at least 1.");
    return 2;
}

int rows = checked(rowsPerScale * scale);
var options = new ParallelOptions { MaxDegreeOfParallelism = workers };
var values = new long[rows];
long expected = CalculateExpected(rows, columns);
long actual = 0;
double bestSerialMs = double.MaxValue;
double bestParallelMs = double.MaxValue;
double bestTotalMs = double.MaxValue;
long bestExpected = 0;
long bestActual = 0;

// Warm up the runtime and thread pool before collecting measurements.
RunOnce(options, values, 100_000, out _, out _, out _);

for (int repetition = 0; repetition < repetitions; repetition++)
{
    long serialStart = Stopwatch.GetTimestamp();
    _ = RunSerial(serialSteps);
    long serialEnd = Stopwatch.GetTimestamp();

    long parallelStart = Stopwatch.GetTimestamp();
    actual = RunParallel(options, values, columns);
    long parallelEnd = Stopwatch.GetTimestamp();

    double serialMs = Stopwatch.GetElapsedTime(serialStart, serialEnd).TotalMilliseconds;
    double parallelMs = Stopwatch.GetElapsedTime(parallelStart, parallelEnd).TotalMilliseconds;
    double totalMs = serialMs + parallelMs;
    if (totalMs < bestTotalMs)
    {
        bestSerialMs = serialMs;
        bestParallelMs = parallelMs;
        bestTotalMs = totalMs;
        bestExpected = expected;
        bestActual = actual;
    }
}

Console.WriteLine($"workers={workers} scale={scale} rows={rows} logical_cores={Environment.ProcessorCount}");
Console.WriteLine($"total_ms={bestTotalMs.ToString("F3", CultureInfo.InvariantCulture)}");
Console.WriteLine($"serial_ms={bestSerialMs.ToString("F3", CultureInfo.InvariantCulture)}");
Console.WriteLine($"parallel_ms={bestParallelMs.ToString("F3", CultureInfo.InvariantCulture)}");
Console.WriteLine($"correct={(bestActual == bestExpected ? "YES" : "NO")}");
return bestActual == bestExpected ? 0 : 1;

static void RunOnce(ParallelOptions options, long[] values, int cols, out long serial, out long parallel, out long total)
{
    serial = RunSerial(100_000);
    parallel = RunParallel(options, values, cols);
    total = serial + parallel;
}

static long RunSerial(int steps)
{
    long sum = 0;
    for (int i = 0; i < steps; i++)
        sum += (long)(i % 97) * (i % 89);
    return sum;
}

static long CalculateExpected(int rows, int cols)
{
    long total = 0;
    for (int row = 0; row < rows; row++)
    {
        int start = row * cols;
        for (int col = 0; col < cols; col++)
        {
            int n = start + col;
            total += (long)(n % 97) * (n % 89);
        }
    }
    return total;
}

static long RunParallel(ParallelOptions options, long[] values, int cols)
{
    Parallel.For(0, values.Length, options, row =>
    {
        long sum = 0;
        int start = row * cols;
        for (int col = 0; col < cols; col++)
        {
            int n = start + col;
            sum += (long)(n % 97) * (n % 89);
        }
        values[row] = sum;
    });

    long total = 0;
    for (int row = 0; row < values.Length; row++)
        total += values[row];
    return total;
}
