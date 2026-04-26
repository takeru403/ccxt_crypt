# **Deep LPPLS: Forecasting of temporal critical points in natural, engineering and financial systems** 

**Joshua Nielsen** _[∗]_ University of Colorado, Boulder `josh.nielsen@colorado.edu` 

**Didier Sornette** _[∗]_ Southern University of Science and Technology (SUSTech) `dsornette@ethz.ch` 

**Maziar Raissi** University of California, Riverside 

```
maziarr@ucr.edu
```

## **Abstract** 

The Log-Periodic Power Law Singularity (LPPLS) model offers a general framework for capturing dynamics and predicting transition points in diverse natural and social systems. In this work, we present two calibration techniques for the LPPLS model using deep learning. First, we introduce the Mono-LPPLS-NN (M-LNN) model; for any given empirical time series, a unique M-LNN model is trained and shown to outperform state-of-the-art techniques in estimating the nonlinear parameters ( _tc, m, ω_ ) of the LPPLS model as evidenced by the comprehensive distribution of parameter errors. Second, we extend the M-LNN model to a more general model architecture, the Poly-LPPLS-NN (P-LNN), which is able to quickly estimate the nonlinear parameters of the LPPLS model for any given time-series of a fixed length, including previously unseen time-series during training. The Poly class of models train on many synthetic LPPLS time-series augmented with various noise structures in a supervised manner. Given enough training examples, the P-LNN models also outperform state-of-the-art techniques for estimating the parameters of the LPPLS model as evidenced by the comprehensive distribution of parameter errors. Additionally, this class of models is shown to substantially reduce the time to obtain parameter estimates. Finally, we present applications to the diagnostic and prediction of two financial bubble peaks (followed by their crash) and of a famous rockslide. These contributions provide a bridge between deep learning and the study of the prediction of transition times in complex time series. 

## **1 Introduction** 

The Log-Periodic Power Law Singularity (LPPLS) model provides a flexible and effective mathematical framework for representing the dynamics and for predicting temporal transition points which occur in a variety of natural and social systems [1]. Examples include the formation of financial bubbles followed by crashes in financial markets, the catastrophic material failure of systems subjected to constant or increasing stress loads [2], transient seismic and other geophysical activities preceding large earthquakes [3, 4, 5], the formation of cusps in the surface curvature on the free surface of a conducting fluid in an electric field [6], vortex collapse of systems of point vortices [7], the finite-time formation of black holes according to the equations of General Relativity of the field metric coupled to a mass field [8, 9], the finite-time formation of fruiting bodies in models of aggregating micro-organisms [10], or in the more prosaic rotating coin (Euler’s disk) [11]. 

> _∗_ These authors contributed equally to this work and are co-corresponding authors. 

Preprint. Under review. 

LPPLS contains five words that combine three concepts, (i) singularity, (ii) power law and (iii) log-periodic, in order of importance. 

The term “singularity” refers to the phenomenon where solutions to a large set of (ordinary or partial) differential equations exist only until a certain “critical” time, _tc_ . Consider the proportional growth equation _[d] dt[p]_[=] _[ rp]_[.][Here,] _[ p]_[ can represent the population of a species, the size of a financial investment,] or the GDP of a country, and _r_ is the growth rate. For a constant _r_ , the solution is an exponentially growing function, _p_ ( _t_ ) = _p_ (0) _e[rt]_ . To understand where a singularity can arise, assume that the growth rate increases with _p_ as _r_ ( _p_ ) = _ηp_ , where _η >_ 0 is a positive constant. In fact, this model reflects the growth of Earth’s human population from around 1800 to the 1960s [12, 13]. This embodies a positive feedback of population on the growth rate. The solution to the new equation _ddtp_[=] _[ ηp]_[2][ is] _[ p]_[(] _[t]_[) =] _tc_ 1 _−t_[, where the critical time] _[ t][c]_[ is determined from the initial condition] _[ p]_[(0) =] _t_[1] _c_[.] The solution exists for all times less than _tc_ , at which point a singularity occurs, i.e., _p_ ( _t_ ) diverges as _t → tc_ . In this case, the mathematical term for _tc_ is a “movable singularity” [14] because its value depends on the initial conditions (and on the structure of the equation). For _t > tc_ , there is no solution. The equation _[d] dt[p]_[=] _[ ηp]_[2][ is said to exhibit a finite-time singularity, a divergence in finite time.] For more general equations, _p_ ( _t_ ) can remain finite at _tc_ and it is its first derivative that diverges, or higher order derivatives. 

The presence of positive feedback (also known as pro-cyclicality in economics) in many dynamical systems leads to behaviors that transiently follow finite-time singular trajectories. A particularly attractive aspect of such mathematical descriptions is that the model contains the prediction of its own demise, the point where it approaches and passes _tc_ . This characteristic allows these models to naturally predict “regime changes” expected around _tc_ . Thus, the estimation of _tc_ is crucial; having a framework to estimate it well could facilitate targeted interventions to either achieve desired outcomes or avoid undesirable ones. 

The second concept “power law” is also illustrated by the above example in which _p_ ( _t_ ) diverges according to a power law singularity function, here with exponent equal to 1. Other finite time 1 singularities can be logarithm like with _−_ ln[ _tc − t_ ], essential like with _e tc −t_ or oscillatory with sin[ _tc_ 1 _−t_[]][ and so on.][One should not confuse this power law singularity with power law distributions.] 

The third concept “log-periodic” refers to the observable signature of the symmetry of discrete scale invariance [1], which corresponds to a partial breaking of the symmetry of continuous scale invariance. Log-periodicity simply means that there is a periodicity in the logarithm of the distance to the critical point and, as a consequence a discrete hierarchy of times to _tc_ which appears on top of the smooth power law structure. The periodicity in log-scale provides an anchor that can be used to improve prediction of _tc_ , similarly to frequency modulation in radio transmission where a tiny signal can be extracted by locking-in on a specific frequency. The simplest expression of a log-periodic function is cos[ _ω_ ln( _tc − t_ )] where _ω_ does not have the meaning or dimension of an angular frequency. It rather represents the value of the ratio _λ_ of the discrete hierarchy of times to _tc_ according to _ω_ = ln2 _π λ_[[1].] 

The simplest LPPLS model that combines the three concepts reads 

**==> picture [324 x 11] intentionally omitted <==**

where _O_ ( _t_ ) is the observable (for instance, the logarithm of the price for the diagnostic of a financial bubble). Among its 7 parameters, the three nonlinear parameters _tc, m_ and _ω_ play special roles. In the regime of interest here where 0 _< m <_ 1, we have _O_ ( _tc_ ) = _A_ and the singularity occurs in the first-order derivative of _O_ ( _t_ ). The sharpness of this singularity is controlled by the exponent _m_ . 

In standard calibration methods, one minimises the sum over all data points of the difference between the observable and the LPPLS model (1). Calculating the corresponding Hessian matrix and diagonalising it, one finds that parameters _tc, ω_ and _m_ in descending order are the most sloppy in a technical sense of the term [15, 16]: the log-likelihood function is the most flat along the direction _tc_ and, unsurprisingly, the determination of the critical time is difficult [17], if not unstable. 

Given these limitations of standard calibration methods, our objective is to investigate the capabilities of neural networks (NNs) as universal function approximators, as highlighted by [18], in estimating the parameters of the LPPLS model. In this study, we present two NN architectures that are specifically designed for this purpose. The first architecture processes a single time-series to solve the inverse problem of optimally identifying the LPPLS parameters for that given time-series. Physics-Informed Neural Networks (PINNs), introduced by [19] and further developed by Faroughi et al. [20], have 

2 

proven effective in addressing inverse problems. They work by incorporating differential equations representing physical laws directly into the architecture of the NN, enabling them to learn solutions that inherently comply with the laws governing the systems they model. Our architecture, largely inspired by PINNs, incorporates the LPPLS functional form in its learning process. Because this model operates on a single time-series, we term it the Mono-LPPLS-NN (M-LNN). 

The second architecture we introduce is designed to operate in a conventional supervised manner, necessitating a large dataset of time-series (features) and their corresponding LPPLS parameters (labels). As no such empirical dataset exists, we generate a large corpus of synthetic time-series with known LPPLS parameters and introduce varying degrees of noise to obfuscate the LPPLS signal. We show that training on the synthetic dataset augmented by noise is sufficient to produce viable parameter estimates for unseen time-series and that its learning transfers to empirical datasets. Further, this class of models has the desirable property of any pre-trained NN model in that it can be deployed for near real-time inference. In our experimentation, we found that this class of models achieves estimations several orders of magnitude faster than existing state-of-the-art techniques on similar hardware configurations (see Table 2 in Appendix A.4 for details). Because this model is presented with many time-series, we term it the Poly-LPPLS-NN (P-LNN). 

In the following sections, we describe the analyzed calibration techniques, which include the Levenberg-Marquardt (LM) method, which stands as the state-of-the-art for LPPLS parameter estimation, and our NN models, the M-LNN and P-LNN architectures. Our experimental design is then outlined, focusing on assessing the effectiveness of these models against the incumbent LM method by testing on a set of synthetic LPPLS series augmented by white noise and/or AR(1) noise. We highlight the performance of each model against both synthetic and real-world datasets. We conclude by discussing the broader implications of our results and proposing directions for future research. 

## **2 Methodology** 

The current state-of-the-art methodology for obtaining estimates for the _tc_ , _m_ , and _ω_ parameters of the LPPLS model is the Levenberg-Marquardt (LM). We describe this calibration technique in Appendix A.1. Here, we focus on presenting the other two NN calibration methods. 

## **2.1 M-LNN Model** 

The M-LNN model is a feed-forward NN that estimates the nonlinear parameters of the LPPLS model from a specific time-series of arbitrary length. The M-LNN is a unique application where a new NN is trained for each empirical time series. This bespoke training approach has the potential to ensure that the model is adjusted to the characteristics of each unique dataset, perhaps offering more reliable parameter estimations. However, the trade-off here is that such an approach requires more computational resources. 

## **2.1.1 Model Architecture** 

The architecture of the M-LNN is defined as follows (we also provide a comprehensive architectural diagram in Figure 1). 

**==> picture [359 x 11] intentionally omitted <==**

where _X_ represents the input time series, _h_ 1 and _h_ 2 are the outputs from the first and second hidden layers, respectively, and _Y_ is the final output layer that yields the LPPLS parameter estimates. The weights _W_ 1 _, W_ 2 _,_ and _Wo_ and biases _b_ 1 _, b_ 2 _,_ and _bo_ facilitate the transformation within the network layers. The ReLU (Rectified Linear Unit) function introduces non-linearity, enabling the network to capture and learn complex data patterns. 

The Mean Squared Error (MSE) is used as the loss function _LMSE_ , which measures the discrepancy between the actual time series data ( _X_ ) and the LPPLS series derived from the estimated parameters (LPPLS( _Y_[ˆ] )). _LMSE_ is the same as the function _F_ ( _tc, m, ω, A, B, C_ 1 _, C_ 2) defined by expression (6) in Appendix A.1 with the change of notations _O_ ( _τi_ ) _→ Xi_ and _A − Bfi − C_ 1 _gi − C_ 2 _hi →_ LPPLS( _Y_[ˆ] ) _i_ , so that LPPLS( _Y_[ˆ] ) _i_ corresponds to the element at the _i_[th] position from the LPPLS time-series derived from the estimated parameters. 

3 

To ensure the model’s adherence to the empirical and theoretical constraints of the LPPLS framework [21], a penalty term is incorporated. This term bounds the parameter estimates within predefined ranges. The formulation of the penalty term should be informed by the appropriate application domain. For the application to the financial bubble diagnostics, these constraints have been discussed in e.g. [22, 23, 24]. The M-LNN penalty is expressed as _LP enalty_ = 3 _α_ » _k_ =1[(max(0] _[, θ][k,]_[min] _[ −][θ][k]_[) + max(0] _[, θ][k][ −][θ][k,]_[max][))][, where] _[ θ][k]_[=1][=] _[ t][c]_[,] _[ θ][k]_[=2][=] _[ m]_[ and] _[ θ][k]_[=3][=] _[ ω]_ and _α_ is the penalty coefficient. _θk,_ min and _θk,_ max define the lower and upper bounds for the corresponding parameters. The specific parameter bounds we use are _t_ 2 _−_ 0 _._ 2 _t_ 2 _≤ tc ≤ t_ 2 + 0 _._ 2 _t_ 2, 0 _._ 1 _≤ m ≤_ 1 and 6 _≤ ω ≤_ 13. The time interval is normalised so that the beginning to the end of the time series is mapped to the unit segment [0 _,_ 1]. _t_ 2 is the end time of the time series (here normalised to 1). 

Figure 1: Diagram of the M-LNN architecture and training process. The network takes an input vector of length _n_ , representing the time-series data for which the LPPLS parameters are to be estimated. The output layer, comprising three nodes, produces the estimated LPPLS parameters _tc_ , _m_ , and _ω_ . These estimates are then utilized to construct the corresponding LPPLS time-series. The Mean Squared Error (MSE) between the input time series ( _X_ ) and the LPPLS time-series is computed as the network’s loss function ( _L_ ), with an additional penalty term to ensure the parameters remain within the designated bounds. 

## **2.1.2 Training procedure** 

Training of the M-LNN model (Eq. 2) shown in Figure 1 is conducted through a gradient descent optimization loop, where the objective is to minimize the combined loss ( _LMSE_ + _LP enalty_ ) over a specified number of epochs. It processes the input data to estimate the LPPLS parameters _tc_ , _m_ , and _ω_ , which are subsequently used to calculate the linear parameters using Eq. 8 n Appendix A.1 and finally the estimated LPPLS time-series. The learning rate is set to 10 _[−]_[2] . Prior to training, the dataset is min-max scaled to normalize the values and ensure consistent training dynamics. The training loop implements backpropagation to adjust the model parameters based on the total loss using the Adam optimizer. The model state is preserved at the epoch where the lowest total loss is achieved, indicative of the most accurate parameter predictions. This state is chosen as the best model fit. 

## **2.2 P-LNN Models** 

The P-LNN model adheres to a traditional machine learning paradigm in that it uses a structured set of training data with corresponding labels. 

## **2.2.1 Training sets** 

Due to the absence of real-world datasets containing labeled LPPLS parameters, synthetic timeseries data must be created to facilitate the training of the P-LNN models. Each variant within the P-LNN family of models undergoes training with a specific noise configuration and a set of 

4 

randomly generated LPPLS parameters (outlined in Table 1 in Appendix A.2). We train three distinct versions of the P-LNN model using differently augmented synthetic datasets. The first model, referred to as P-LNN-100K, is trained on synthetic data augmented with white noise. The second model, P-LNN-100K-AR1, utilizes synthetic data with AR(1) (autoregressive model of order 1) noise. Lastly, the P-LNN-100K-BOTH model is trained on a combination of synthetic data, augmented with both white and AR(1) noises, mixed in approximately equal proportions. This diversification in training setups allows us to explore the impact of noise characteristics on the model’s performance. We describe the generation of these synthetic datasets in the following section. 

## **2.2.2 Generation of noisy LPPLS time series used for training** 

Given a time-series of length _n_ generated by some known LPPLS parameters, _S_ = _{s_ 1 _, s_ 2 _, . . . , sn}_ , we generate a noisy version _S[′]_ = _{s[′]_ 1 _[, s][′]_ 2 _[, . . . , s][′] n[}]_[ with] _[ s][′] i_[=] _[s][i]_[+] _[ η][i]_[where] _[ η][i][∼N]_[(0] _[, α]_[2][)][.][The] standard deviation _α_ of the additive white noise quantifies its amplitude. Examples of obtained noisy synthetic LPPLS time series used for training data are shown in the supplemental material section in Figure 7. 

Real time series described by the LPPLS model are often characterised by residuals that are not white noise [25, 26, 27]. The simplest extension of white noise to account for some memory is the AR(1) noise process. We thus also generate noisy synthetic LPPLS time series _s[′] i_[=] _[s][i]_[ +] _[ η][i]_[with] AR(1) noise defined by _ηt_ = _ϕ · ηt−_ 1 + _εt, t_ = 1 _,_ 2 _, . . . , n_ , where _εt_ follows a normal distribution _σ_[2] _N_ (0 _, σ_[2] ). The variance _ση_[2][of the AR(1) noise] _[ η][t]_[is given by] _[ σ] η_[2][=] 1 _−ϕ_[2][.] 

## **2.2.3 Model Architecture** 

The P-LNN model is configured with an input layer, four hidden layers, and an output layer. Forward propagation through the network is defined by the following: 

**==> picture [373 x 25] intentionally omitted <==**

where _Wi_ and _bi_ are the weights and biases of the _i_ -th layer, respectively. The ReLU function introduces non-linearity after each hidden layer, except for the output layer, which linearly combines the inputs from the last hidden layer to produce the output _Y_ which represents the 3 nonlinear parameters of the LPPLS model which we wish to estimate. 

## **2.2.4 Training procedure** 

The training process of the P-LNN model focuses on directly optimizing its ability to estimate LPPLS parameters, rather than comparing the original time-series with the estimated one derived from these parameters. This means that the loss function is chosen to be the sum of the squares of the three differences between the true and estimated LPPLS nonlinear parameters _tc.m, ω_ . Initially, the NN is configured with specific architectural dimensions tailored to the input time-series data. Here, we use 252 nodes corresponding to time windows of _n_ = 252 time points. Training occurs over 20 epochs, determined empirically to allow ample iterations for learning and weight updates to achieve satisfactory loss. Each epoch processes data in batches of 8 randomly selected noisy LPPLS time series. This value of 8 is chosen to balance memory resources and gradient descent efficiency. Batch processing introduces stochasticity into training, enhancing adaptability. The learning rate is set to 10 _[−]_[5] . Before training, the dataset undergoes min-max scaling to normalize values and ensure consistent training dynamics. Loss curves for each model are included in Figures [8, 9, 10] in the appendix. 

## **2.3 Experimental Design** 

The objective of our experiment is to assess the capability of the parameter estimation techniques developed in this study. We focus on the LPPLS model parameters: critical time ( _tc_ ), exponent ( _m_ ), and log-periodic oscillation frequency ( _ω_ ), under various noise conditions. We want to systematically explore a comprehensive range of these parameters to understand the robustness and accuracy of the estimation techniques. To facilitate this, we randomly generate scenarios from the range of values for _tc_ , _m_ , _ω_ , and noise levels, as summarized in Table 1 in Appendix A.2. We establish 

5 

Figure 2: A diagram of the P-LNN architecture. The network accepts an input vector of length 252 representing a fixed-length time-series for which you want to obtain the LPPLS estimated parameters. Its output layer consists of three nodes which represent the LPPLS parameters _tc_ , _m_ and _ω_ . Next, we calculate the loss ( _L_ ) by taking the MSE between the network output and the true LPPLS parameters used to generate the batch of synthetic LPPLS series. 

250 unique scenarios providing a dense sampling of the parameter space for evaluation. For each unique scenario, we generate a time series data with known LPPLS parameters, overlaying them with noise as described in the methodology section 2.2.2. This setup allows for a precise ground truth against which the performance of each estimation technique is compared. By analyzing the estimation accuracy across all scenarios, we provide a comprehensive comparative analysis of the each model’s effectiveness in parameter estimation across diverse conditions. We also record the wall-clock timing for each technique and report results in Table 2 in Appendix A.4. 

## **3 Results** 

## **3.1 Synthetic Data** 

The relative performances of the M-LNN and P-LNN models are assessed via the cumulative distribution function (CDF) of estimation errors. For each model, we generate four cumulative distribution functions (CDFs): one for the errors on _tc_ , another for the errors on _m_ , a third for the error on _ω_ and the fourth for the mean squared error (MSE) between the resulting calibrated LPPLS and the ground truth. Figure 3 shows these CDFs organized by rows according to the nature of the noise used to generate the synthetic noisy LPPLS time series used to train the models. 

Using CDFs for performance comparison provides a full distributional view of all the characteristics of the competing models, which is better than usual statistics using average errors, quantiles and other point-wise metrics. The first important observation is that the M-LNN and P-LNN models tend to overperform the standard LM model, as seen from their stochastic dominance. For instance, the M-LNN model is first-order stochastic dominant to the LM model for all three errors on the three nonlinear parameters. 

6 

Figure 3: Cumulative distribution function (CDF) of absolute parameter error per estimation technique organized along rows for three classes of noise used in model training and ordered in four columns according to the variable whose error is quantified. 

The P-LNN-100K model excels in minimizing smaller errors, demonstrating a sensitivity to parameter deviations. In contrast, the P-LNN-100K-BOTH model shows a greater tolerance for small to intermediate-sized errors but has fewer large errors, suggesting a trade-off in training with both white and AR(1) noise. This balance implies that, while training with just white noise prevents mis-learning AR(1) structures, a mixed noise approach enhances the model’s robustness against large errors. 

The MSE distributions are less informative compared to the individual parameter distributions. The trained models do not distinguish themselves much in the resulting distance between calibrated and input time series. The MSE of the time series is a weak discriminating factor. That is, the models whose goal is to minimize the error between the observed time series and the time series constructed with the estimated LPPLS parameters do not necessarily yield accurate estimations of the actual parameters. This indicates that MSE minimization alone does not sufficiently differentiate model performance. This finding supports the notion of refining the calibration method by incorporating a penalty for errors in critical parameters like _tc_ . 

## **3.2 Empirical Data** 

To assess the transferability of the NN models to empirical data, we consider three datasets: (1) the daily adjusted closing price from the Nasdaq Composite Index from 1997 to 2000, a period encompassing the Dot-com bubble; (2) the daily adjusted closing price from the ProShares UltraSilver ETF from 2010 to 2011; (3) a dataset from the Veslemannen rockslide in 2019 [28]. Each empirical dataset is resampled such that there are 252 observations preceding the critical time. This is to accommodate the current structure of the P-LNN model requiring an input size of 252. For each dataset, multiple calibrations are performed over a series of predefined observation windows within the time series data. Each window shifts the starting and ending value in order to systematically explore different temporal contexts. The ultimate goal is to identify the critical time _tc_ , which indicates an impending peak or crash in the time series, as predicted by each model. 

We plot the actual time series data alongside the model fits and their extensions to visually assess the accuracy of each model’s predictions. The visualization also includes probability density functions (PDFs) of the predicted _tc_ values across different calibration windows, providing a statistical view of each model’s predictions. These plots allow us to compare the consistency and reliability of each modeling approach in identifying critical times in synthetic datasets designed to mimic real-world financial or physical systems exhibiting critical dynamics. 

7 

Figure 4: Dot-com bubble: the Nasdaq composite index price is plotted as a function of time (dark line) together with the LPPLS fits of the three competing models. The time interval of calibration goes from _t_ 1 (green vertical dotted-dashed line) to _t_ 2 (vertical red dotted-dashed line) and is represented in grey. We place ourselves in the “present” time _t_ 2 so that all data to the right of _t_ 2 is not seen and corresponds to the out-of-sample or future evolution that we aim to predict, and in particular, the actual _tc_ . Thus, all PDFs are constructed at time _t_ 2. This realised critical time is interpreted to lie between the time of the price peak (black dotted-dashed vertical line) and the trough of its drawdown (black dashed vertical line). This range is indicated in shaded red colour. The M-LNN model (orange line) forecasts reasonably well the critical time, as evidenced from its PDF of _tc_ ’s that overlaps largely the interval of the realised drawdown. The LM model (blue line) predicts _tc_ ’s that are too late and with more variability in its predictions, reflected in its wider PDF spread. The P-LNN-100K model (purple line) captures the price trend well, with a narrower PDF indicating a higher concentration of _tc_ predictions that are slightly early compared with the range of the actual critical time. 

Figure 5: 2011 Silver bubble: the silver AGQ price is plotted as a function of time (dark line) together with the LPPLS fits of the three competing models. Same meaning of the different lines as in figure 4. In particular, the “present” time _t_ 2 is indicated by the vertical red dotted-dashed line and the goal is to predict the subsequent behavior and especially the realized critical time _tc_ of the crash. This time is well-defined by the vertical black dotted-dashed line indicating the time when the silver price peaked followed by an abrupt crash. The comparison of the three PDFs shows the significant superior performance of the NN models with the M-LNN model (orange line) providing an excellent prediction. 

## **4 Limitations** 

A limitation of our study arises from the methodology used to generate both the training and testing datasets. We employed the same synthetic data generation technique for creating both sets of data. While this approach ensures consistency across training and testing phases, it also introduces potential biases towards the models’ performance, as they are evaluated on data that may not 

8 

Figure 6: Vaslemannen rockslide [28]: the cumulative displacement of the rockmass is plotted as a function of time. The rockslide occurs at the time indicated by the vertical black dotted-dashed line. Same meaning of the different lines as in figure 4. The LM method predicts a _tc_ much too early. In fact, it seems to interpret the latest acceleration just before present time _t_ 2 as the imminent occurrence of the rockslide. In contrast, the two NN models give excellent forecasts with a slight superiority for the M-LNN method. 

adequately represent real-world variability and complexity. However, the good performance on the three empirical data sets, which are both unseen during the training and containing unknown noise structures, augurs well for the robustness of our NN models. 

A second limitation is the limited complexity of the noise decorating the LPPLS trajectories in the synthetic sets using in the supervised training of P-LNN Models. The residuals of LPPLS calibrations to real data are likely to be more structured than a white noise or even an AR(1) process as shown e.g. in [25, 26, 27]. Future works will need to extend the present methodology to noises that possess both long-range correlations and non-Gaussian fat tailed properties in the spirit of Ref. [29]. Indeed, one should always remember that the complete specification of a model includes both the model itself and the noise. Noise specification is often an afterthought of modellers while it should be an integral part of the model. 

We have tested the performance of the trained NN models on three empirical datasets, with very encouraging results. However, this small sample size does not fully capture the diversity and complexity of real-world phenomena that could be modeled by NNs. A broader array of empirical datasets encompassing a more varied set of critical events may reveal novel properties of both the LPPLS structure and its residuals. This could inspire the development of more sophisticated LNN models, including generalised LPPLS formalisms in the spirit of Ref. [30] and more powerful NN architectures. 

## **5 Conclusion** 

Our research confirms the capability of NN models, specifically Mono-LPPLS-NN (M-LNN) and Poly-LPPLS-NN (P-LNN) models in estimating the parameters of the LPPLS model. This is demonstrated by our finding that they exhibit first-order stochastic dominance over the standard Levenberg-Marquardt (LM) method. Notably, the P-LNN-100K model trained with just white noise excelled in minimizing small errors, whereas the P-LNN-100K-BOTH model, trained with a blend of white noise and AR(1) noise, showed proficiency in reducing large errors, thus illustrating a balance in noise training methodologies. 

The insights from our analysis underscore the need for a sophisticated approach in training these Poly NN models, particularly emphasizing the role of noise diversity in enhancing robustness and error. The observed variations in performance across different noise configurations indicate that tailored training strategies could significantly improve model adaptability and the accuracy of parameter estimation. One promising research path is the exploration of curriculum learning, as proposed by [31]. This methodology posits that NNs may achieve superior generalization and accelerated convergence if the training examples are presented in an increasingly complex sequence. This strategy resonates 

9 

with the idea of progressively intensifying noise complexity, which could potentially improve learning efficiency and model’s ability to generalize. 

Another research prospect stemming from this study involve the use of a larger variety of noise diversity and how that may impact parameter estimation error, especially by extending AR(1) noise with more sophisticated long-memory processes representing the rich dynamics of financial volatility. This could provide further insight into model behavior. Next, particularly for the Poly class of models, there exists a considerable scope for architectural innovation. Adopting advanced architectures like recurrent neural networks (RNNs) or transformers could mitigate the constraints associated with the fixed size of the input time-series data. 

Finally, developing more intricate calibration techniques, potentially by embedding penalties for specific types of errors, could improve the precision in parameter estimation. Further empirical validation also emerges as an essential area of further research, necessitating the application of trained models to real-world datasets to corroborate their efficacy and utility in forecasting finite-time singularities across diverse domains. 

Our research bridges the gap between NN methodologies and the analysis of temporal critical phenomena, offering promising directions for future investigations. The potential to predict finitetime singularities signalling regime shifts and transitions with improved accuracy has important consequences for both theoretical research and practical applications in natural, engineering and social sciences. 

10 

## **References** 

- [1] D. Sornette, Discrete scale invariance and complex dimensions, Physics Reports 297, 239–270, 1998 (extended version at http://xxx.lanl.gov/abs/cond-mat/9707114) 

- [2] J.-C. Anifrani, C. Le Floc’h, D. Sornette and B. Souillard, Universal Log–periodic correction to renormalization group scaling for rupture stress prediction from acoustic emissions, J.Phys.I France 5 (6) 631-?638, 1995. 

- [3] D. Sornette and C.G. Sammis, Complex critical exponents from renormalization group theory of earthquakes: Implications for earthquake predictions, J.Phys.I France 5, 607-?619 (1995) 

- [4] D. Sornette, E. Mearns and S. Wheatley, Revisiting the predictability of the Haicheng and Tangshan earthquakes, Symmetry 13, 1206, 2021, https://doi.org/10.3390/sym13071206 

- [5] E. Mearns and D. Sornette, The Great 1976 Tangshan Earthquake: Learning from the 1966-1976 Chinese Prediction Program, Cambridge Scholar Publishing, Lady Stephenson Library, Newcastle upon Tyne, NE6 2PA, UK, 2021. 

- [6] N.M. Zubarev, Formation of root singularities on the free surface of a conducting Euid in an electric field, Phys. Lett. A 243, 128-131 1998. 

- [7] X. Leoncini, L. Kuznetsov, G.M. Zaslavsky, Motion of three vortices near collapse, Phys. Fluids 12, 1911-1927, 2000. 

- [8] M.W. Choptuik, Universality and scaling in gravitational collapse of a massless scalar, Phys. Rev. Lett. 70, 9-12, 1999. 

- [9] M.W. Choptuik, Critical behaviour in gravitational collapse, Progr. Theoret. Phys. 136 (Suppl.), 353-365, 1999. 

- [10] M. Rascle and C. Ziti, Finite-time blow-up in some models of chemotaxis, J. Math. Biol. 33, 388-414, 1995. 

- [11] H.K. Moffatt, Euler’s disk and its finite-time singularity, Nature 404, 833-834, 2000. 

- [12] A. Johansen and D. Sornette, Finite-time singularity in the dynamics of the world population and economic indices, Physica A: Statistical Mechanics and its Applications 294 (3-4), 465-502, 2001. 

- [13] A. Korotayev, A. Malkov and D.A. Khaltourina, Introduction to social macrodynamics. Secular cycles and millennial trends Publisher: Editorial URSS, 2006 

- [14] C.M. Bender and S.A. Orszag, Advanced Mathematical Methods for Scientists and Engineers: Asymptotic Methods and Perturbation Theory, Springer; 1999th edition (October 29, 1999). 

- [15] D. S. Brée, D. Challet, and P. P. Peirano, Prediction accuracy and sloppiness of log-periodic functions, Quantitative Finance, vol. 13, no. 2, pp. 275-280, 2013. `https://doi.org/10.1080/14697688.2011. 607467` 

- [16] V. Filimonov, G. Demos and D. Sornette, Modified Profile Likelihood Inference and Interval Forecast of the Burst of Financial Bubbles, Quantitative Finance, 17 (8), 1167-1186, 2017. 

- [17] G. Demos and D. Sornette, Birth or burst of financial bubbles: which one is easier to diagnose? Quantitative Finance 17 (5), 657-675, 2017. 

- [18] K. Hornik, M. Stinchcombe, and H. White, "Multilayer feedforward networks are universal approximators," Neural Networks, vol. 2, no. 5, pp. 359-366, 1989. `https://www.sciencedirect.com/science/ article/pii/0893608089900208` 

- [19] M. Raissi, P. Perdikaris, and G.E. Karniadakis, "Physics-informed neural networks: A deep learning framework for solving forward and inverse problems involving nonlinear partial differential equations," Journal of Computational Physics, vol. 378, pp. 686-707, 2019. `https://www.sciencedirect.com/ science/article/pii/S0021999118307125` 

- [20] S. A. Faroughi, N. M. Pawar, C. Fernandes, M. Raissi, S. Das, N. K. Kalantari, and S. K. Mahjour, "Physics-Guided, Physics-Informed, and Physics-Encoded Neural Networks and Operators in Scientific Computing: Fluid and Solid Mechanics," Journal of Computing and Information Science in Engineering, vol. 24, no. 4, pp. 040802, 2024. `https://doi.org/10.1115/1.4064449` 

11 

- [21] H. Saleur and D. Sornette, Complex exponents and log-periodic corrections in frustrated systems, J.Phys.I France 6 (3), 327-355, 1996. 

- [22] D. Sornette and A. Johansen, Significance of log-periodic precursors to financial crashes, Quantitative Finance 1 (4), 452-471, 2001. 

- [23] D. Sornette, Why Stock Markets Crash: Critical Events in Complex Financial Systems, Princeton University Press, 2002 (re-edited in 2017 with a new preface). 

- [24] D. Sornette, G. Demos, Q. Zhang, P. Cauwels, V. Filimonov, and Q. Zhang, Real-Time Prediction and Post-Mortem Analysis of the Shanghai 2015 Stock Market Bubble and Crash, Journal of Investment Strategies 4 (4), 77-95, 2015. 

- [25] W.-X. Zhou and D. Sornette, Generalized q-Analysis of Log-Periodicity: Applications to Critical Ruptures, Phys. Rev. E - art. no. 046111, 6604 N4 PT2:U129-U136 (2002) 

- [26] W.-X. Zhou and D. Sornette, Non-Parametric Analyses of Log-Periodic Precursors to Financial Crashes, Int. J. Mod. Phys. C 14 (8), 1107-1126 (2003) 

- [27] L. Lin, R.E. Ren and D. Sornette, The Volatility-Confined LPPL Model: A Consistent Model of ‘Explosive’ Financial Bubbles With Mean-Reversing Residuals, International Review of Financial Analysis 33, 210225 (2014) 

- [28] L. Kristensen, J. Czekirda, I. Penna, B. Etzelmüller, P. Nicolet, J. Santiago Pullarello, L.H. Blikra, I. Skrede, S. Oldani, A. Abellan, Movements, failure and climatic control of the Veslemannen rockslide, Western Norway, Landslides 18, 1963-1980, 2021, `https://doi.org/10.1007/s10346-020-01609-x` . 

- [29] W.-X. Zhou and D. Sornette, Statistical Significance of Periodicity and Log-Periodicity with Heavy-Tailed Correlated Noise, Int. J. Mod. Phys. C 13 (2), 137-170, 2002. 

- [30] S. Gluzman and D. Sornette, Log-periodic route to fractal functions, Phys. Rev. E 65, 036142, 2002, 

- [31] Y. Bengio, J. Louradour, R. Collobert, and J. Weston, "Curriculum learning," in _Proceedings of the 26th Annual International Conference on Machine Learning_ (ICML ’09), pp. 41–48, Association for Computing Machinery, New York, NY, USA, 2009. `https://doi.org/10.1145/1553374.1553380` 

- [32] V. Filimonov and D. Sornette, "A stable and robust calibration scheme of the log-periodic power law model," Physica A: Statistical Mechanics and its Applications, vol. 392, no. 17, pp. 3698-3707, 2013. `https://www.sciencedirect.com/science/article/pii/S0378437113003087` 

- [33] J.J. Moré, The Levenberg-Marquardt algorithm: Implementation and theory, in Numerical Analysis, ed. G.A. Watson, Springer Berlin Heidelberg, Berlin, Heidelberg, pp. 105–116, 1978. `https://link. springer.com/chapter/10.1007/BFb0067700` 

12 

## **A Appendix / supplemental material** 

## **A.1 Standard Calibration of LPPLS via Levenberg-Marquardt (LM)** 

The standard calibration method proceeds as follows. First, Eq. 1 is modified so as to reduce the complexity of the calibration process by reformulating the linear parameter _C_ and non-linear parameter _ϕ_ in terms of two linear parameters _C_ 1 = _C_ cos _ϕ_ and _C_ 2 = _C_ sin _ϕ_ , yielding 

**==> picture [275 x 11] intentionally omitted <==**

where 

**==> picture [265 x 44] intentionally omitted <==**

The 3 nonlinear parameters _{tc, m, ω}_ and 4 linear parameters _{A, B, C_ 1 _, C_ 2 _}_ are calibrated by minimising 

**==> picture [346 x 29] intentionally omitted <==**

where _n_ denotes the length of the input time-series and _fi_ = _f_ ( _τi_ ) _, gi_ = _g_ ( _τi_ ) and _hi_ = _h_ ( _τi_ ). Following [32], we proceed in two steps. First, at fixed values of _tc, m, ω_ , the 4 linear parameters are estimated by solving the optimization problem: 

**==> picture [317 x 18] intentionally omitted <==**

which is done analytically by solving the following matrix equation obtained from the first-order condition of (7) 

**==> picture [329 x 50] intentionally omitted <==**

Reporting the values _A_[ˆ] ( _tc, m, ω_ ) _, B_[ˆ] ( _tc, m, ω_ ) _, C_[ˆ] 1( _tc, m, ω_ ) _, C_[ˆ] 2( _tc, m, ω_ ) in expression (6) gives the reduced loss function for the 3 nonlinear parameters 

**==> picture [362 x 18] intentionally omitted <==**

Next, the 3 nonlinear parameters can be determined by solving the following nonlinear optimization problem: 

**==> picture [273 x 17] intentionally omitted <==**

The LM algorithm is then used to find the best estimation of the three nonlinear parameters _tc, m, ω_ as it offers an efficient interplay between gradient descent and Gauss-Newton methods to accelerate convergence. Ref. [33] discusses the algorithm’s efficiency in navigating the parameter space of nonlinear models in order to calibrate their parameters. 

13 

## **A.2 Parameters for generating noisy LPPLS series** 

Table 1: Parameter ranges and values for generating synthetic LPPLS time series for P-LNN Models. Each synthetic dataset is split into 100,000 training samples and 33,333 validation samples. Parameter values for _tc_ , _m_ , and _ω_ are randomly chosen within the specified ranges. The noise amplitude represents a percentage of the total function range, which is always 1, as the training data is rescaled to be in the range [0 _,_ 1]. 

|Model|Noise Type|Noise Amplitude|
|---|---|---|
|P-LNN-100K|White|0_._01to0_._15|
|P-LNN-100K-AR1|AR1|0_._01to0_._05|
|P-LNN-100K-BOTH|White and AR(1)|White: 0_._01to0_._15, AR1: 0_._01to0_._05|
|Parameters for Generating Synthetic Data:|||
|Parameter||Range or Value|
|_tc_||_t_2to_t_2+ 50(days)|
|_m_||0_._1to0_._9|
|_ω_||6to13|
|Autoregressive Coefficient (_ϕ_)||0_._9|



## **A.3 Synthetic Training Data Plots** 

Figure 7: Random samples of LPPLS training data with white & AR(1) noise augmentation. 

14 

## **A.4 Wall-clock timings** 

Table 2: Average Execution Times and Standard Deviations for Each Calibration Technique. Each method performed 250 calibration trials conducted on identical hardware configurations to ensure comparability. Wall-clock times were recorded, averaged, and their standard deviations calculated to assess the variability of each technique. Notably, the P-LNN-* models demonstrate computational efficiency that is orders of magnitude faster than the LM method 

|Method|Average Time (s)|Standard Deviation (s)|
|---|---|---|
|LM|3.5795|8.4000|
|M-LNN|11.5002|4.7944|
|P-LNN-100K|0.0052|0.00052|
|P-LNN-100K-AR1|0.0052|0.0021|
|P-LNN-100K-BOTH|0.0050|0.00061|



## **A.5 Compute** 

For model training, we used Google Cloud Platform’s Tesla V100-SXM2 GPUs with 16GB of memory. Each variation of P-LNN model required approximately 1.5 hours of compute time on these GPUs. Additionally, we conducted hyperparameter tuning to optimize model performance based on our loss metric. This involved a grid search across various combinations of epochs, learning rates, and batch sizes, structured as 125 configurations. Due to the use of a reduced dataset size for these experiments, the training time for each configuration ranged from 15 to 30 minutes. The combined compute time for the main model training was approximately 4.5 hours, and the hyperparameter tuning phase cumulatively required approximately 46 hours. 

## **A.6 P-LNN-* training** 

This set of figures illustrates the training and validation loss curves for the Poly models (white, AR(1), and combined noise) over 20 epochs. Each curve demonstrates a consistent decrease in loss, indicating effective learning and generalization capabilities of the models. 

Figure 8: The loss curve for the P-LNN-100K model trained with white noise. 

15 

Figure 9: The loss curve for the P-LNN-100K model trained with AR(1) noise. 

Figure 10: The loss curve for the P-LNN-100K model trained with both white and AR(1) noise. 

16 

