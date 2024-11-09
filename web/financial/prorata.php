//========================================
//=       ======  =====  ====  ==  ====  =
//=  ====  ====    ====  ====  ==  ====  =
//=  ====  ===  ==  ===  ====  ==  ====  =
//=  ===   ==  ====  ==  ====  ==  ====  =
//=      ====  ====  ==   ==   ==        =
//=  ====  ==        ===  ==  ===  ====  =
//=  ====  ==  ====  ===  ==  ===  ====  =
//=  ====  ==  ====  ====    ====  ====  =
//=  ====  ==  ====  =====  =====  ====  =
//========================================
//
// Script Name  : prorata.php
// Author       : Ronan Allen
// Date         : 10/10/2024
// Description  : This script calculates pro rata credits based on monthly costs
//                and number of days to pro rate.
//
//========================================
<!DOCTYPE html>
<html>
<head>
    <title>Pro Rata Calculator</title>
    <style>
        .container {
            display: flex;
            justify-content: center;
            align-items: center;
            height: 100vh;
            font-family: Arial, sans-serif;
        }
        .calculator {
            border: 1px solid #c44d9f;
            padding: 20px;
            border-radius: 5px;
            box-shadow: 0 2px 5px rgba(0, 0, 0, 0.1);
        }
        body {
            background-color: #0a0a0a;
            color: #c44d9d;
        }
        input {
            background-color: #FFCCDF;
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="calculator">
            <h2>Pro Rata Calculator</h2>
            <form method="post">
                <label for="monthlyCost">Monthly Cost:</label>
                <input type="number" step="0.01" name="monthlyCost" required><br><br>
                <label for="daysToProRata">Days to Pro Rata:</label>
                <input type="number" name="daysToProRata" required><br><br>
                <button type="submit">Calculate</button>
            </form>
            
            <?php
            if ($_SERVER["REQUEST_METHOD"] == "POST") {
                $monthlyCost = $_POST["monthlyCost"];
                $daysToProRata = $_POST["daysToProRata"];

                $currentMonth = date('n');
                $daysInMonth = date('t', mktime(0, 0, 0, $currentMonth));

                $proRataCredit = ($monthlyCost / $daysInMonth) * $daysToProRata;

                echo "<div style='margin-top: 20px;'><b>Pro Rata Credit:</b> $" . number_format($proRataCredit, 2) . "</div>";
            }
            ?>
        </div>
    </div>
</body>
</html>
